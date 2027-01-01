"""Passive startup observation, presentation and host lifetime."""
from struct import pack
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import boot_progress as progress,state,cli,session
from phoneemu.savestates import save_state,load_state,export_context
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_host_media import host_case  # noqa:F401
from test_ot756_cli_defaults import window_fixture


STORAGE_EXPECTATION = ('Post-Home storage expected: 20000 quanta; '
                       'extended work adds 40000 (60000 total)')


def cpu(m):return export_context(m.cpu.save())


def test_real_bulk_run_reports_during_epoch_loop_without_instruction_or_state_fields(controlled_library,monkeypatch):
    m=controlled_library;messages=[];fields=set(vars(m));before=cpu(m)
    observer=progress.attach(m,messages.append);assert len(observer.hooks)==3
    # Declared host scheduling fixture: no CPU instructions execute in this test.
    monkeypatch.setattr(m.cpu,'run',lambda count:None)
    assert m.run(5001,quantum=1)=='budget_exhausted'
    assert messages==['[OT756] Boot progress: 5000/~70000 quanta']
    assert cpu(m)==before and set(vars(m))==fields and m.instruction_entries==0
    progress.detach(m)


def test_exact_steps_stop_at70k_and_messages_do_not_repeat(controlled_library):
    m=controlled_library;messages=[];o=progress.attach(m,messages.append)
    for q in range(5000,105001,5000):
        m.quanta=q;o.after_epoch();o.after_epoch()
    assert messages==[f'[OT756] Boot progress: {q}/~70000 quanta'for q in range(5000,70001,5000)]
    progress.detach(m)


def camera_pixels(lcd, fmt=16):
    """Declare the already observed camera artwork's sampled GRAM colors."""
    lcd.gram_written_count = progress.WIDTH * progress.HEIGHT
    lcd.gram_pixel_writes = lcd.gram_written_count
    lcd.projection_issue = None
    for x, y, color in progress.CAMERA_PIXELS:
        index = y * progress.WIDTH + x
        red, green, blue = color >> 8, (color >> 4) & 15, color & 15
        lcd.gram_pixels[index] = (red << 12 | green << 7 | blue << 1 if fmt == 16
                                  else red << 14 | green << 8 | blue << 2)
        lcd.gram_formats[index] = fmt


@pytest.mark.parametrize('fmt', (16, 18))
def test_camera_notice_follows_visible_artwork_without_projection_or_guest_hooks(
        controlled_library, monkeypatch, fmt):
    m = controlled_library
    messages = []
    o = progress.attach(m, messages.append)
    lcd = m.board.lcd
    monkeypatch.setattr(lcd, 'projection', lambda: pytest.fail('Progress projected the LCD'))
    m.quanta = 16992
    o.after_epoch()
    assert not messages
    camera_pixels(lcd, fmt)
    m.quanta = 17024
    o.after_epoch()
    assert messages == ['[OT756] Camera startup animation stage reached']
    assert set(o.hooks) == {*progress.HOME_INITIALIZERS, progress.RETURN}
    m.quanta += 2 * progress.CAMERA_SAMPLE_QUANTA
    o.after_epoch()
    assert len(messages) == 1
    progress.detach(m)


@pytest.mark.parametrize('change', ('incomplete', 'unavailable', 'pending-sample', 'wrong-color'))
def test_camera_notice_requires_complete_matching_lcd_content(controlled_library, change):
    m = controlled_library
    messages = []
    o = progress.attach(m, messages.append)
    lcd = m.board.lcd
    camera_pixels(lcd)
    if change == 'incomplete':
        lcd.gram_written_count -= 1
    elif change == 'unavailable':
        lcd.projection_issue = 'unvalidated native window'
    elif change == 'pending-sample':
        lcd.pending_sample = 0
    else:
        x, y, _ = progress.CAMERA_PIXELS[-1]
        lcd.gram_pixels[y * progress.WIDTH + x] = 0
    m.quanta = 17024
    o.after_epoch()
    assert not messages and not o.camera
    progress.detach(m)


def set_queue(m, length):
    handle = 0x03162000
    m.w32(0x03161594, handle)
    m.write(handle + 0x1C, pack('<HHH', length, handle & 0xFFFF, ~handle & 0xFFFF))


def owner(m,entry=progress.HOME_28):
    tcb,base,size,sp=0x1BBC,0x35000,0x2000,0x36BC0
    m.w32(0x2D30,tcb);m.w32(tcb+0x18,base);m.w32(tcb+0x1C,size);m.w32(base,0x03E3D585)
    m.write(0x032A6959,b'\x0c\x01\x02');m.write(0x032A694D,b'\x02')
    m.write(0x032A69B0,b'\x01');m.write(0x032A69A4,b'\x02')
    pointers=[0x205,0x03010000,0x03010100,0x03010200,0x03010300,0x03010400]
    for i,value in enumerate(pointers):m.w32(0x032A680C+24*2+4*i,value)
    for address,value in zip((0x032A695C,0x032A6960,0x032A6964,0x032A6968),
                             (pointers[4],pointers[5],pointers[3],pointers[2])):m.w32(address,value)
    m.write(pointers[1],b'\xff\x0f\0\0\0\0\0\0')
    m.cpu.set_reg(10,base);m.cpu.set_reg(13,sp);m.cpu.set_reg(4,entry|1);m.cpu.set_reg(14,progress.RETURN+1)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return pointers


def hook(o,m,pc,width=2):
    m.cpu.branch(pc|1);before=cpu(m);o._capture(m.uc,pc,width,None);assert cpu(m)==before


@pytest.mark.parametrize('home_quantum,initializer,header', [
    (50000, progress.HOME_28, b'\x1c\0\x0b\x1c'),
    (50001, progress.HOME_27, b'\x1b\0\x0b\x01'),
    (130500, progress.HOME_27, b'\x1b\0\x0b\x1c'),
])
def test_controlled_home_requires_actual_entry_return_and_committed_owner_without_lcd(
        controlled_library,monkeypatch,home_quantum,initializer,header):
    m=controlled_library;messages=[];o=progress.attach(m,messages.append);p=owner(m,initializer)
    o.camera = True
    get=type(m.board).__getattribute__
    monkeypatch.setattr(type(m.board),'__getattribute__',lambda self,name:
        pytest.fail('Read LCD after camera detection')if name=='lcd'else get(self,name))
    monkeypatch.setattr(progress,'sha256',lambda *a:pytest.fail('Repeated code hash'))
    hook(o,m,initializer);assert o.entry is not None
    hook(o,m,progress.RETURN);assert o.returned is not None
    m.quanta=home_quantum-500;o.after_epoch();assert not messages
    m.write(p[1],header);m.quanta=home_quantum;o.after_epoch()
    home_label = ('Home (static) (0x001B)' if initializer == progress.HOME_27
                  else 'Home (animated) (0x001C)')
    assert messages==['[OT756] Native Home initialization stage reached: ' + home_label,
                      '[OT756] ' + STORAGE_EXPECTATION]
    assert o.home_at == home_quantum and not o.hooks and progress.reporter(m) is o
    set_queue(m, 0)
    m.quanta = home_quantum + 1
    o.after_epoch()
    assert messages[-1] == f'[OT756] Post-Home storage queue empty ({home_quantum + 1} quanta)'
    assert o.closed and progress.reporter(m) is None
    m.quanta=(home_quantum//5000+1)*5000;o.after_epoch();assert len(messages)==3
    progress.detach(m)


def test_post_home_uses_real_queue_length_and_continues_past_estimate(controlled_library):
    m = controlled_library
    messages = []
    o = progress.attach(m, messages.append)
    p = owner(m)
    hook(o, m, progress.HOME_28)
    hook(o, m, progress.RETURN)
    m.write(p[1], b'\x1c\0')
    m.quanta = home = 54506
    o.after_epoch()
    m.quanta = home + 5000
    o.after_epoch()  # The zero reset pointer does not establish an empty queue.
    set_queue(m, 75)
    m.quanta = home + 10000
    o.after_epoch()
    set_queue(m, 1)
    m.quanta = home + 20000
    o.after_epoch()
    m.quanta = home + 25000
    o.after_epoch()
    m.quanta = home + 65000
    o.after_epoch()
    assert not o.closed
    set_queue(m, 0)
    m.quanta += progress.QUEUE_SAMPLE_QUANTA
    o.after_epoch()
    assert messages == [
        '[OT756] Native Home initialization stage reached: Home (animated) (0x001C)',
        '[OT756] ' + STORAGE_EXPECTATION,
        '[OT756] Post-Home storage: 59506/~74506 quanta · queue unavailable',
        '[OT756] Post-Home storage: 64506/~74506 quanta · queue 75',
        '[OT756] Post-Home storage: 74506/~74506 quanta · queue 1',
        '[OT756] Extended Post-Home storage: 79506/~114506 quanta · queue 1',
        '[OT756] Extended Post-Home storage: 119506/~114506 quanta · queue 1',
        '[OT756] Post-Home storage queue empty (119634 quanta)',
    ]
    assert o.closed and progress.reporter(m) is None
    progress.detach(m)


@pytest.mark.parametrize('change',['entry-r4','entry-lr','return-sp','return-r4','return-tcb',
                                   'header','wrong-home-view','binding'])
def test_incomplete_home_proofs_never_announce_home(controlled_library,change):
    m=controlled_library;messages=[];o=progress.attach(m,messages.append);p=owner(m)
    if change=='entry-r4':m.cpu.set_reg(4,0)
    if change=='entry-lr':m.cpu.set_reg(14,0x50001)
    hook(o,m,progress.HOME_28)
    if change=='return-sp':m.cpu.set_reg(13,0x36BC4)
    if change=='return-r4':m.cpu.set_reg(4,0)
    if change=='return-tcb':m.w32(0x2D30,0x1BFC)
    hook(o,m,progress.RETURN)
    header={'header':b'\xff\x0f\0\0','wrong-home-view':b'\x1b\0\x0b\x1c'}
    m.write(p[1],header.get(change,b'\x1c\0\x0b\x1c'))
    if change=='binding':m.w32(0x032A6964,p[3]+4)
    m.quanta=130000;o.after_epoch();assert not any('Home'in s for s in messages)and o.failed is None
    progress.detach(m)


def test_save_load_has_no_progress_graph_and_explicit_rebind_retires_old_hooks(controlled_library,tmp_path):
    m=controlled_library;o=progress.attach(m,lambda message:None)
    path=tmp_path/'state.ppst';save_state(m,path)
    with zipfile.ZipFile(path)as z:assert 'boot_progress'not in z.read('manifest.json').decode()
    clone=load_state(m,path);assert progress.reporter(clone)is None
    progress.rebind(m,clone);assert o.closed and not o.hooks and progress.reporter(m)is None
    n=progress.reporter(clone);assert n is not None and n.home_at is None and not n.camera
    state.dispose(clone);assert n.closed and progress.reporter(clone)is None


def test_console_failure_detaches_without_changing_guest(controlled_library):
    m=controlled_library;o=progress.attach(m,lambda message:(_ for _ in()).throw(OSError('console closed')))
    m.quanta=5000;before=cpu(m);o.after_epoch()
    assert cpu(m)==before and o.closed and not o.hooks
    progress.detach(m)


def test_destination_failure_keeps_the_other_destination_live(controlled_library):
    m = controlled_library
    statuses = []

    def failed_console(_message):
        raise OSError('console closed')

    o = progress.attach(m, failed_console, set_status=statuses.append)
    for q in (5000, 10000):
        m.quanta = q
        o.after_epoch()
    assert statuses == ['Boot progress: 5000/~70000 quanta', 'Boot progress: 10000/~70000 quanta']
    assert progress.reporter(m) is o
    progress.detach(m)


def test_custom_midi_never_attaches_boot_observation(host_case,monkeypatch):
    monkeypatch.setattr(progress,'attach',lambda *a,**k:pytest.fail('Host-only MIDI has no boot progress'))
    assert cli.main(host_case.args+['--mute'])==0


def test_window_routes_quanta_and_stages_through_status(controlled_library, monkeypatch, tmp_path, capsys):
    machine = controlled_library
    initialize = progress.HOME_28
    pointers = owner(machine, initialize)
    _, _, ui, _, settings = window_fixture(monkeypatch, tmp_path, [None] * 3)

    def run(_count):
        observer = progress.reporter(machine)
        assert observer is not None
        machine.quanta = 5000
        observer.after_epoch()
        camera_pixels(machine.board.lcd)
        machine.quanta = 5032
        observer.after_epoch()
        machine.quanta = 10000
        observer.after_epoch()
        hook(observer, machine, initialize)
        hook(observer, machine, progress.RETURN)
        machine.write(pointers[1], b'\x1c\0')
        observer.after_epoch()
        set_queue(machine, 9)
        machine.quanta = 10001
        observer.after_epoch()
        machine.quanta = 15000
        observer.after_epoch()
        set_queue(machine, 0)
        machine.quanta += progress.QUEUE_SAMPLE_QUANTA
        observer.after_epoch()
        return 'budget_exhausted'

    monkeypatch.setattr(machine, 'run', run)
    _, result, status, _ = session.run_windowed(machine, settings, max_quanta=1)
    assert (result, status) == ('budget_exhausted', 2)
    assert ui.statuses[:9] == [
        'Starting original firmware',
        'Boot progress: 5000/~70000 quanta',
        'Camera startup animation stage reached',
        'Camera startup animation stage reached · 10000/~70000 quanta',
        'Native Home initialization stage reached: Home (animated) (0x001C)',
        STORAGE_EXPECTATION,
        'Post-Home storage: 10001/~30000 quanta · queue 9',
        'Post-Home storage: 15000/~30000 quanta · queue 9',
        'Post-Home storage queue empty (15128 quanta)',
    ]
    assert progress.reporter(machine) is None
    assert capsys.readouterr().out.splitlines() == [
        '[OT756] Boot progress: 5000/~70000 quanta',
        '[OT756] Camera startup animation stage reached',
        '[OT756] Boot progress: 10000/~70000 quanta',
        '[OT756] Native Home initialization stage reached: Home (animated) (0x001C)',
        '[OT756] ' + STORAGE_EXPECTATION,
        '[OT756] Post-Home storage: 10001/~30000 quanta · queue 9',
        '[OT756] Post-Home storage: 15000/~30000 quanta · queue 9',
        '[OT756] Post-Home storage queue empty (15128 quanta)',
    ]


@pytest.mark.parametrize('action',['reset_requested','load_state_requested'])
def test_session_rebinds_only_successfully_adopted_replacement(monkeypatch,tmp_path,action):
    m,n,ui,calls,settings=window_fixture(monkeypatch,tmp_path,[action,None])
    rebound=[];monkeypatch.setattr(progress,'rebind',lambda old,new:rebound.append((old,new)))
    adopted,_,status,_=session.run_windowed(m,settings,max_quanta=0)
    assert adopted is n and status==0 and rebound==[(m,n)]


def test_rejected_load_keeps_current_progress_binding(monkeypatch,tmp_path):
    m,n,ui,calls,settings=window_fixture(monkeypatch,tmp_path,['load_state_requested',None])
    monkeypatch.setattr(session,'SlotStore',lambda *a,**k:type('Slots',(),{
        'slot':1,'load':lambda self:(_ for _ in()).throw(ValueError('bad state'))})())
    monkeypatch.setattr(progress,'rebind',lambda *a:pytest.fail('Rejected load must retain source observer'))
    adopted,_,_,_=session.run_windowed(m,settings,max_quanta=0);assert adopted is m
