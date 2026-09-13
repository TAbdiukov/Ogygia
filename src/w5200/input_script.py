"""Deterministic physical-key scripts use exactly the window's scancode map."""
import json
from pathlib import Path
from .input import PhysicalKeyMap, scancode_names

class InputScript:
    def __init__(self,path,config):
        self.events=json.loads(Path(path).read_text(encoding='utf8'))
        if not isinstance(self.events,list): raise ValueError('Input script must be a JSON event array')
        self.keymap=PhysicalKeyMap(config)
        self.scancodes=scancode_names()
        self.delivered=set()
        for event in self.events:
            if set(event)-{'after','quanta','tick','physical','action'}: raise ValueError('Unknown input script event field')
            if event.get('physical') not in self.scancodes: raise ValueError('Unknown input script physical key')
            if event.get('action') not in (0,1): raise ValueError('Input action must be 0 or 1')
            if any(not isinstance(event.get(k,0),int) or event.get(k,0)<0 for k in ('quanta','tick')):
                raise ValueError('Input script times must be nonnegative integers')
    def deliver(self,machine):
        for index,event in enumerate(self.events):
            if index in self.delivered: continue
            if event.get('after') and not machine.milestones.get(event['after']): continue
            if machine.quanta<event.get('quanta',0) or machine.virtual_ticks<event.get('tick',0): continue
            transition=self.keymap.transition(self.scancodes[event['physical']],event['action'])
            if transition: machine.queue_key(*transition)
            self.delivered.add(index)
