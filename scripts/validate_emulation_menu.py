"""Exercise live menu settings against an external firmware, using SDL events."""
import argparse,json,os,sys
from pathlib import Path
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from PIL import Image
from w5200.config import load_config
from w5200.machine import Machine
from w5200.display import PygameUI
from w5200.trace import Trace
from phoneemu.at_interfaces import ATInterfaceManager


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('firmware',type=Path)
    p.add_argument('--output',required=True,type=Path)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    cfg=load_config()
    cfg['audio']['playback']=False
    cfg['nvram'].update(path=str(a.output/'w5200.nv'),fresh=True)
    trace=Trace(a.output)
    m=Machine(a.firmware,cfg,trace)
    interfaces=ATInterfaceManager(m)
    ui=PygameUI(m.display,cfg['input'],emulation_config=cfg)
    ui.set_at_interfaces(interfaces)
    pg=ui.pg
    rows=[]
    def click(rect):
        for kind in (pg.MOUSEBUTTONDOWN,pg.MOUSEBUTTONUP):
            pg.event.post(pg.event.Event(kind,button=1,pos=rect.center))
        m.run(1,ui=ui)
    def pixels(label):
        assert not ui.menu_open
        for name,rect in [('main',ui.main_rect),('secondary',ui.secondary_rect)]:
            if rect is None:continue
            assert ui.screen.get_rect().contains(rect)
            expected=m.display.frames[name].image.convert('RGB').resize(rect.size,Image.Resampling.NEAREST)
            assert pg.image.tobytes(ui.screen.subsurface(rect),'RGB')==expected.tobytes()
        rows.append(dict(step=label,scale=ui.scale,mode=ui.scale_mode,
                         window=list(ui.screen.get_size()),available=list(ui.available_bounds),secondary=ui.secondary_rect is not None))
        pg.image.save(ui.screen,str(a.output/(label+'.png')))
    try:
        assert m.run(400,ui=ui)=='budget_exhausted'
        assert m.milestones['nonblank_frame'] and m.milestones['secondary_frame']
        assert not ui.allow_any and interfaces.state('native')['endpoint']=='off' and ui.scale_mode=='auto'
        pixels('default-auto')
        key_count=m.callbacks.completed_keys
        auto_bounds=ui.available_bounds
        initial_scale=ui.scale
        click(ui.menu_button)
        click(ui.menu_rows[0])
        assert cfg['display']['show_secondary'] is False and ui.secondary_rect is None
        assert ui.available_bounds==auto_bounds
        assert ui.scale==ui.fit_scale(auto_bounds)
        click(ui.menu_button)
        pixels('secondary-hidden')
        click(ui.menu_button)
        click(ui.menu_rows[0])
        assert ui.available_bounds==auto_bounds and ui.scale==initial_scale
        click(ui.scale_edit_rect)
        pg.event.post(pg.event.Event(pg.TEXTINPUT,text='3'))
        pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN,scancode=pg.KSCAN_RETURN))
        pg.event.post(pg.event.Event(pg.KEYUP,key=pg.K_RETURN,scancode=pg.KSCAN_RETURN))
        m.run(1,ui=ui)
        assert cfg['display']['scale']==3 and ui.scale==3
        click(ui.menu_button)
        pixels('fixed-3x')
        click(ui.menu_button)
        click(ui.scale_auto_rect)
        click(ui.menu_button)
        pg.event.post(pg.event.Event(pg.VIDEORESIZE,size=(1000,950),w=1000,h=950))
        m.run(2,ui=ui)
        assert ui.scale==4 and cfg['display']['scale']=='auto'
        pixels('resized-auto')
        click(ui.menu_button)
        click(ui.menu_rows[2])
        assert cfg['input']['allow_any'] and m.text_input.enabled
        click(ui.menu_rows[2])
        assert not cfg['input']['allow_any']
        # Neither scale-entry Enter nor any menu click is a phone key.
        assert m.callbacks.completed_keys==key_count
        click(ui.menu_button)
        click(ui.menu_tabs['interfaces'])
        assert interfaces.state('native')['endpoint']=='off'
        pg.image.save(ui.screen,str(a.output/'interfaces-off.png'))
        click(ui.interface_items['native','console'])
        assert interfaces.state('native')['endpoint']=='console'
        terminal=interfaces._endpoints['native'][1]
        pg.event.post(pg.event.Event(pg.TEXTINPUT,text='ATI',window=terminal.window))
        pg.event.post(pg.event.Event(pg.KEYDOWN,key=pg.K_RETURN,window=terminal.window))
        m.run(300,ui=ui)
        reply=terminal.output.decode('latin1')
        assert 'LG-G5200 GSM Mobile Station' in reply and 'OK' in reply
        pg.image.save(terminal.window.get_surface(),str(a.output/'at-console.png'))
        click(ui.menu_tabs['interfaces'])
        pg.image.save(ui.screen,str(a.output/'interfaces-console.png'))
        click(ui.interface_items['native','off'])
        assert interfaces.state('native')['endpoint']=='off' and not terminal.connected
        m.run(1,ui=ui)  # Consume SDL focus notifications from window destruction.
        if ui.menu_open:
            click(ui.menu_tabs['interfaces'])
        pixels('final-both-displays')
        assert m.callbacks.completed_keys==key_count
        click(ui.menu_button)
        click(ui.numpad_original_rect)
        assert cfg['input']['numpad_arrangement']=='original'
        assert ui.keymap.by_scancode[pg.KSCAN_KP7].firmware_code==8
        click(ui.numpad_phone_rect)
        assert cfg['input']['numpad_arrangement']=='phone'
        assert ui.keymap.by_scancode[pg.KSCAN_KP7].firmware_code==6
        click(ui.menu_button)
        result=dict(passed=True,steps=rows,at_interfaces=interfaces.snapshot(),
                    phone_keys_from_menu=m.callbacks.completed_keys-key_count,
                    milestones=m.milestones,at_reply=reply,config=cfg)
        (a.output/'validation.json').write_text(json.dumps(result,indent=2),encoding='utf8')
        print('EMULATION_MENU_PASS',json.dumps(rows),flush=True)
    finally:
        m.audio.close()
        m.snapshot('emulation_menu_validation')
        ui.close()
        trace.close()
    return 0


if __name__=='__main__':raise SystemExit(main())
