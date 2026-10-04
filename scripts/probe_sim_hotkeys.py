"""Bounded real-firmware F9 insertion/removal through the production host UI."""
import argparse, json, os, sys
from pathlib import Path
os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from w5200.config import load_config
from w5200.machine import Machine
from w5200.display import PygameUI
from w5200.trace import Trace

p=argparse.ArgumentParser()
p.add_argument("firmware",type=Path)
p.add_argument("--output",type=Path,default=Path("artifacts/devices/lg-w5200/sim-hotkeys"))
p.add_argument("--insert-limit",type=int,default=3000)
p.add_argument("--remove-limit",type=int,default=1000)
a=p.parse_args()
config=load_config()
config["nvram"].update(fresh=True,path=None,read_only=False)
config["sim"]["inserted"]=False
config["display"]["scale"]=2
trace=Trace(a.output,"sim,queue,lcd,probe")
m=Machine(a.firmware,config,trace)
ui=PygameUI(m.display,config["input"])
observed=[]
original_received=m.native_message_received
def received(task,message):
    original_received(task,message)
    if message and message["event"] in (0x1208,0x1402,0x3405,0x1401,0x3403,0x1207):
        record=dict(quanta=m.quanta,task=task,message=message)
        observed.append(record);m.trace("probe","native_message_received",**record)
m.native_message_received=received

def state():
    return dict(quanta=m.quanta,driver=m.read(0x08007C68,1)[0],cached=m.read(0x08007C87,1)[0],
                sim=m.sim.snapshot(),frame=m.display.frames["main"].digest,
                completed_phone_keys=m.callbacks.completed_keys)
def f9():
    pg=ui.pg
    for kind in (pg.KEYDOWN,pg.KEYUP):
        pg.event.post(pg.event.Event(kind,scancode=pg.KSCAN_F9,key=pg.K_z,unicode="9"))
    m.run(1,ui=ui)

results={}
try:
    m.run(400,ui=ui)
    assert m.milestones.get("nonblank_frame")
    assert not m.sim.card.inserted
    results["before"]=state()
    ui.pg.image.save(ui.screen,str(a.output/"before-insert.png"))
    f9()
    for _ in range(a.insert_limit):
        m.run(1,ui=ui)
        if m.sim.card.transactions>=20 and not m.sim.active:break
    assert m.sim.card.inserted and m.sim.card.resets>=1
    assert m.sim.card.transactions>0
    results["inserted"]=state()
    ui.pg.image.save(ui.screen,str(a.output/"after-insert.png"))
    removed_after=m.quanta
    f9()
    for _ in range(a.remove_limit):
        m.run(1,ui=ui)
        removal_ui=any(row["quanta"]>=removed_after and row["task"]==64
                       and row["message"]["event"]==0x3405
                       and row["message"]["payload_prefix"].startswith("3d02") for row in observed)
        if removal_ui and not m.sim.active and m.sim.pending_presence is None:break
    assert not m.sim.card.inserted
    assert m.sim.pending_presence is None and not m.sim.active
    assert removal_ui
    assert any(row["quanta"]>=removed_after and row["task"]==20
               and row["message"]["event"]==0x1208 for row in observed)
    assert m.callbacks.completed_keys==0
    m.run(100,ui=ui)
    results["removed"]=state()
    results["received"]=observed
    results["event_boundary"]="SDL physical F9 -> host sim_toggle -> original detector/UART -> original tasks -> GUI"
    ui.pg.image.save(ui.screen,str(a.output/"after-remove.png"))
    m.snapshot("sim_hotkeys_probe_complete")
    (a.output/"hotkeys-probe.json").write_text(json.dumps(results,indent=2))
    print("HOTKEYS_PROBE",json.dumps(results))
except Exception as exc:
    m.snapshot("sim_hotkeys_failure: "+str(exc))
    (a.output/"partial-results.json").write_text(json.dumps(results,indent=2))
    raise
finally:
    ui.close();m.audio.close();trace.close()
