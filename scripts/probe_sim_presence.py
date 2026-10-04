"""Bounded evidence probe: original SIM detector with a scoped host presence input."""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from unicorn import UC_HOOK_CODE
from w5200.config import load_config
from w5200.machine import Machine
from w5200.trace import Trace

parser=argparse.ArgumentParser()
parser.add_argument("firmware",type=Path)
parser.add_argument("--output",type=Path,default=Path("artifacts/devices/lg-w5200/sim-removal-forensics/runtime"))
a=parser.parse_args()
config=load_config()
config["nvram"].update(fresh=True,path=None,read_only=False)
config["sim"]["inserted"]=False
trace=Trace(a.output,"sim,queue,lcd,probe")
m=Machine(a.firmware,config,trace)
active={"value":None}
sentinel=config["memory"]["hle_base"]+config["memory"]["hle_size"]-0x100
predicate=m.code_base+0x530C0
detector=m.code_base+0x4BB00
observed=[]
original_received=m.native_message_received
def received(task,message):
    original_received(task,message)
    if message and message["event"] in (0x1208,0x1402,0x3405,0x2313,0x1401,0x3403,0x1207):
        row=dict(quanta=m.quanta,task=task,message=message)
        observed.append(row);m.trace("probe","native_message_received",**row)
m.native_message_received=received

def presence(uc,address,size,user):
    if active["value"] is not None:
        assert m.cpu.reg(14)==m.code_base+0x4BB11
        assert m.read(address,4)==bytes.fromhex("01207047")
        m.pending=("stop","probe_presence_input")
        uc.emu_stop()
def returned(uc,address,size,user):
    assert active["value"] is not None
    m.pending=("stop","probe_detector_return")
    uc.emu_stop()
m.uc.hook_add(UC_HOOK_CODE,presence,begin=predicate,end=predicate)
m.uc.hook_add(UC_HOOK_CODE,returned,begin=sentinel,end=sentinel)

def state():
    return dict(quanta=m.quanta,present=m.sim.card.inserted,
        driver_state=m.read(0x08007C68,1)[0],cached_presence=m.read(0x08007C87,1)[0],
        ready=m.read(0x080FCE5C,2).hex(),sim_service=m.sim.snapshot(),
        frame=m.display.frames["main"].digest if "main" in m.display.frames else None)

def detect(value):
    info=None
    for _ in range(400):
        info=m.callbacks._safe_context()
        if info and not m.sim.active and not m.at.active and not m.audio_worker.active:break
        m.run(1)
    else:raise RuntimeError("No safe native context for the bounded SIM detector probe")
    m.sim.card.set_inserted(value)
    m.sim.pending_tx=0;m.sim.pending_presence=None
    sources=(m.sim,m.at,m.callbacks)
    methods=[(obj,obj.maybe_start) for obj in sources]
    for obj,method in methods:obj.maybe_start=lambda:False
    before=m.cpu.snapshot();saved=m.cpu.save();origin=m.native.current()
    entry_state=state();active["value"]=bool(value)
    m.cpu.set_reg(14,sentinel|1);m.cpu.branch(detector|1)
    try:
        for _ in range(300):
            outcome=m.run(1)
            if outcome=="probe_presence_input":
                m.trace("probe","scoped_presence",value=int(value),pc=m.cpu.reg(15),lr=m.cpu.reg(14))
                m.cpu.return_call(int(value))
            elif outcome=="probe_detector_return":
                assert m.native.current()["tcb"]==origin["tcb"]
                assert m.cpu.reg(13)==before["registers"][13]
                m.cpu.restore(saved)
                assert m.cpu.snapshot()==before
                m.resume_guest=True
                result=dict(value=value,entry=entry_state,exit=state(),complete_cpu_restoration=True)
                m.trace("probe","detector_complete",**result)
                return result
        raise RuntimeError("Original detector did not return within 300 bounded quanta")
    finally:
        active["value"]=None
        for obj,method in methods:obj.maybe_start=method

results={}
try:
    results["bootstrap_result"]=m.run(400)
    results["baseline"]=state()
    results["insert"]=detect(True)
    # Remove at the original cached-present state; no UI or RTOS bytes are set.
    results["remove"]=detect(False)
    results["continuation_result"]=m.run(120)
    results["final"]=state()
    results["received"]=observed
    m.snapshot("original_detector_presence_probe_complete")
    (a.output/"presence-probe.json").write_text(json.dumps(results,indent=2))
    print("PRESENCE_PROBE",json.dumps(results))
except Exception as exc:
    m.snapshot("presence_probe_failure: "+str(exc))
    raise
finally:
    m.audio.close()
    trace.close()
