"""Original shutdown register tail under declared retired-initializer inputs.

This executes B2787A..96 (D0 clear then PIN condition/store), stopping before
unrelated pin-mode B49FB4. It proves stored register behavior, not the whole
shutdown producer or physical End key. Native continuation supplies that scope.
"""
from copy import deepcopy
import pytest
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot756 import channel_parameters as p
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_channel_config import channel,rmw  # noqa:F401
from test_ot756_channel_parameters import protected,old_record
from test_ot756_external_link import start,until

@pytest.fixture
def retired(channel):
    for index in range(9):rmw(channel,index)
    assert channel.board.channel_config.step==9
    assert channel.board.channel_config.configuration[p.PIN]==7
    return channel

def tail(m,stop=0x03B27896):
    start(m,0x03B2787A,((14,0x03B42885),))
    until(m,stop,budget=5,quantum=20)

@pytest.mark.parametrize('old',(7,4,0xA55C,0xFFFF))
def test_original_shutdown_stored_halfword_tail_preserves_initializer(retired,old,monkeypatch):
    m=retired
    if old!=7:m.board.write(p.PIN,2,old)
    historical=old_record(m);ticks=m.board.timers.elapsed_ticks;irq=deepcopy(m.board.interrupts.snapshot())
    flash=m.flash.snapshot()
    reads=[];original=m.board.read
    def observed_read(address,width):
        value=original(address,width)
        reads.append((address,width,value))
        return value
    with monkeypatch.context() as patch:
        patch.setattr(m.board,'read',observed_read)
        tail(m)
    assert reads==[(p.D0,2,10),(p.PIN,2,old)]
    expected=old if old&7==4 else 3
    assert m.board.read(p.PIN,2)==expected and m.board.configuration[p.D0]==2
    assert old_record(m)==historical and historical['configuration'][p.PIN]==7
    assert m.board.channel_config.configuration[p.D0]==10
    rows=[x for x in m.board.transactions if x['pc'] in (0x03B2787C,0x03B27884,0x03B27888,0x03B27894)]
    assert [(x['operation'],x['address'],x['value']) for x in rows]==[
        ('read',p.D0,None),('write',p.D0,2),('read',p.PIN,None)]+([] if old&7==4 else [('write',p.PIN,3)])
    assert m.board.timers.elapsed_ticks==ticks and m.board.interrupts.snapshot()==irq
    assert m.flash.snapshot()==flash
    m.board.validate_state();m.board.channel_config.validate_state()

@pytest.mark.parametrize('boundary',(0x03B27888,0x03B2788A,0x03B27896))
def test_original_shutdown_tail_archive_replacement_preserves_source(retired,tmp_path,boundary):
    m=retired;tail(m,boundary);before=protected(m);path=tmp_path/f'CONTROLLED-shutdown-pin-{boundary:x}.ppst'
    save_state(m,path);clone=load_state(m,path)
    assert clone is not m and protected(clone)==protected(m)==before
    if boundary!=0x03B27896:until(clone,0x03B27896,budget=5,quantum=20)
    assert clone.board.read(p.PIN,2)==3 and old_record(clone)==old_record(m)
    assert protected(m)==before

@pytest.mark.parametrize('changed',('width','value-bool','value-wide','address-float','lease','historical-pin','retired-owner'))
def test_post_initializer_pin_rejects_invalid_storage_atomically(retired,changed):
    m=retired;start(m,0x50000)
    if changed=='lease':m.device_transaction=(object(),p.PIN,p.PIN+2)
    elif changed=='historical-pin':m.board.channel_config.configuration[p.PIN]=False
    elif changed=='retired-owner':m.board.channel_config.owner={'sp':0x2A34,'frame':bytes(16)}
    before=protected(m)
    with pytest.raises(Trap):
        if changed=='width':p.read(m,p.PIN,4)
        elif changed=='value-bool':p.write(m,p.PIN,2,False)
        elif changed=='value-wide':p.write(m,p.PIN,2,0x10000)
        elif changed=='address-float':p.read(m,float(p.PIN),2)
        elif changed=='lease':p.write(m,p.PIN,2,3)
        else:m.board.read(p.PIN,2)
    assert protected(m)==before

@pytest.mark.parametrize('active',(False,True))
def test_pin_remains_exclusive_before_retired_initializer(channel,active):
    m=channel
    if active:m.board.read(p.C0,2)
    before=protected(m)
    assert not p.owns_site(m,p.PIN)
    with pytest.raises(Trap):m.board.read(p.PIN,2)
    assert protected(m)==before
    m.board.configuration[p.PIN]=3
    with pytest.raises(ValueError,match='stored channel halfwords'):m.board.validate_state()


def test_known_post_initializer_pin_is_plain_hardware_storage(retired,monkeypatch):
    m=retired;start(m,0x50000);historical=old_record(m);ticks=m.board.timers.elapsed_ticks
    def no_guest_read(*args):pytest.fail('current pin storage reads expired task/caller metadata')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',no_guest_read)
        assert m.board.read(p.PIN,2)==7
        m.board.write(p.PIN,2,3)
        assert m.board.read(p.PIN,2)==3
    assert old_record(m)==historical and m.board.timers.elapsed_ticks==ticks
