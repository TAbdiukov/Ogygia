"""LG-specific native SIM transport and shared card compatibility exports."""
from phoneemu.sim_card import SimCard, bcd_digits


class NativeSimTransport:
    """Run original SIM UART and physical-presence handlers on a safe task stack.

    Host transitions use original sub_4BB00. Its compiled constant presence
    predicate is replaced only for that scoped callback. Native code allocates
    removal messages and changes driver state; the host creates no GUI event.
    """
    def __init__(self,machine,card):
        from unicorn import UC_HOOK_CODE
        self.machine,self.cpu,self.card=machine,machine.cpu,card
        self.sentinel=machine.config['memory']['hle_base']+machine.config['memory']['hle_size']-12
        self.active=None;self.saved=None;self.pending_tx=0;self.pending_presence=None
        self.completed=0
        self.firmware_ready=False
        self.detector=machine.code_base+0x4BB00
        self.presence_address=machine.code_base+0x530C0
        machine.uc.hook_add(UC_HOOK_CODE,self.return_hook,begin=self.sentinel,end=self.sentinel)
        machine.uc.hook_add(UC_HOOK_CODE,self.presence_hook,begin=self.presence_address,end=self.presence_address)
        reset=machine.code_base+0x531CC
        machine.uc.hook_add(UC_HOOK_CODE,self.reset_hook,begin=reset,end=reset)

    def reset_hook(self,uc,address,size,user):
        if self.cpu.reg(0)==1:
            self.card.reset()
        else:
            self.card.rx.clear();self.card.header.clear();self.card.data.clear();self.card.pending_data=0
        self.pending_tx=0
        self.machine.trace('sim','reset_line',released=self.cpu.reg(0)==1,inserted=self.card.inserted,**self.machine.context())

    def presence_hook(self,uc,address,size,user):
        work=self.active
        if not work or work['kind']!='presence' or work['presence_sampled']:
            return
        info=self.machine.native.current()
        if not info or info['tcb']!=work['tcb']:
            return
        from unicorn import UcError
        try:
            matched=(address==self.presence_address and self.cpu.reg(15)==address
                     and self.cpu.cpsr&0x20 and self.cpu.reg(14)==self.machine.code_base+0x4BB11
                     and self.cpu.reg(13)==work['sp']-12
                     and self.machine.read(address,4)==bytes.fromhex('01207047'))
        except UcError:
            matched=False
        if not matched:
            self.machine.pending=('trap','Scoped SIM presence predicate changed opcode, caller, state or stack')
            uc.emu_stop()
            return
        work['presence_sampled']=True
        self.machine.trace('sim','physical_presence_sample',inserted=work['presence'],
                           pc=address,lr=self.cpu.reg(14),confidence='TENTATIVE host card-detect boundary')
        # A code-hook PC change skips the compiled MOV/BX pair; regression tests
        # execute this through the real CPU backend and verify native continuation.
        self.cpu.return_call(int(work['presence']))

    def read(self,address,size,fallback):
        if address==0x80100008:return (fallback&~0x40)|(0x40 if self.card.rx else 0)
        if address==0x8010000a:return self.card.rx.popleft() if self.card.rx else 0
        return fallback

    def write(self,address,size,value):
        if address==0x80100006:
            self.card.transmit(value&255)
            self.pending_tx+=1
            self.machine.trace('sim','uart_tx',value=value&255,pending_tx=self.pending_tx,**self.machine.context())

    def set_inserted(self,value):
        value=bool(value)
        if self.card.inserted==value:return
        self.card.set_inserted(value)
        self.pending_tx=0
        self.pending_presence=value if self.card.config.get('presence_detection',True) else None
        self.machine.trace('sim','host_transition',inserted=value,quanta=self.machine.quanta,
                           native_detection=self.pending_presence is not None)

    def maybe_start(self):
        m=self.machine
        if self.active:return False
        kind=None
        if self.pending_presence is not None:kind='presence'
        elif self.pending_tx:kind='tx'
        elif self.card.rx:kind='rx'
        if kind is None:return False
        info=m.callbacks._safe_context()
        if info is None:return False
        state=m.read(0x08007C68,1)[0]
        if kind=='rx' and state not in (1,2,4,5,7):return False
        if kind=='tx' and state not in (5,7):return False
        target=m.code_base+{'rx':0x4AE40,'tx':0x4B038,'presence':0x4BB00}[kind]
        self.saved=self.cpu.save()
        self.active=dict(kind=kind,tcb=info['tcb'],task=info['logical_id'],sp=self.cpu.reg(13),
                         cpu=self.cpu.snapshot(),target=target|1,state=state)
        if kind=='tx':self.pending_tx-=1
        if kind=='presence':
            self.active.update(presence=self.pending_presence,presence_sampled=False)
            self.pending_presence=None
        self.cpu.set_reg(14,self.sentinel|1);self.cpu.branch(target|1)
        m.trace('sim','native_service_start',**{k:v for k,v in self.active.items() if k!='cpu'})
        return True

    def return_hook(self,uc,address,size,user):
        self.machine.pending=('sim_return',None) if self.active else ('trap','Unexpected SIM service return')
        uc.emu_stop()

    def on_return(self):
        from .trace import Trap
        work=self.active;info=self.machine.native.current()
        if (not work or not info or info['tcb']!=work['tcb'] or self.cpu.reg(13)!=work['sp']
                or self.cpu.reg(15)!=self.sentinel):
            raise Trap('SIM service returned on a different task, stack or sentinel')
        if work['kind']=='presence' and not work['presence_sampled']:
            raise Trap('Original SIM detector returned without its scoped presence sample')
        self.cpu.restore(self.saved)
        if self.cpu.snapshot()!=work['cpu']:raise Trap('SIM service CPU restoration failed')
        self.active=None;self.saved=None;self.completed+=1
        self.machine.trace('sim','native_service_complete',kind=work['kind'],completed=self.completed,
                           state=self.machine.read(0x08007C68,1)[0],rx=list(self.card.rx))

    def snapshot(self):return dict(card=self.card.snapshot(),active=self.active,pending_tx=self.pending_tx,
                                   pending_presence=self.pending_presence,completed=self.completed,
                                   presence_detection=self.card.config.get('presence_detection',True),
                                   firmware_ready=self.firmware_ready)
