"""Run the external image's original AT parser and capture serial replies."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from w5200.machine import Machine
from w5200.config import load_config
from w5200.trace import Trace

out=Path('artifacts/devices/lg-w5200/at-console-probe')
c=load_config();c['nvram'].update(path=None,fresh=True)
t=Trace(out,'at,assertion,lcd,poll')
m=Machine(sys.argv[1],c,t)
a=m.at
a.output=lambda row:print('AT',json.dumps(row),flush=True)
for command in ['AT','ATI','AT+CSQ','AT+COPS?','AT+THISCOMMANDDOESNOTEXIST']:
    a.submit(command)
reason='budget_exhausted'
try:
    for _ in range(20):
        reason=m.run(20)
        if a.completed==5 and not a.active:
            reason='at_commands_completed'
            break
    print('AT_STATE',json.dumps(a.snapshot()),flush=True)
except Exception as error:
    reason=str(error);print('PROBE_ERROR',reason,flush=True)
finally:
    m.snapshot(reason)
    (out/'at-summary.json').write_text(json.dumps(a.snapshot(),indent=2))
    m.audio.close()
    t.close()
