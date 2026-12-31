import json
import struct
from time import monotonic
from unicorn import *
from phoneemu.machine import CoreMachine
from phoneemu.memory import rounded
from ...cpu_compatibility import W5200InstructionPolicy
from . import hardware
from ...loader import Firmware
from ...devices import Devices
from ...trace import Trap
from ...display import Display
from ...flash import NorFlash
from ...native_rtos import NativeRtosObserver
from ...callbacks import NativeCallbacks
from ...deferred import NativeAudioWorker
from ...sim import SimCard, NativeSimTransport
from ...sound import W5200Audio
from ...atconsole import NativeATConsole
from ...network import NativeLocalNetwork
from ...battery import NativeBatteryAdc
from ...kernel import Kernel
from phoneemu.timing import HostTickClock
from ...config import validate_scale
from ...text_input import NativeTextInput
from ...input import validate_numpad_arrangement

# Keep the SDL event loop responsive during long native boot instruction bursts.
WINDOW_CPU_SLICE = 10000
WINDOW_POLL_INTERVAL = 1 / 60
REALTIME_KEY_SERVICE_QUANTUM = 1000
W5200_V309_SHA256 = "a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed"
VOICE_MEMO_CONTEXT_LOAD_OFFSET = 0x1F3ED6
TIMER_SLOT_LOAD_OFFSET = 0x288B8
TIMER_SLOT_TABLE = 0x08038DDD
TIMER_SLOT_COUNT = 152


class LGW5200Machine(CoreMachine):
    """W5200 firmware/RTOS and devices composed over the shared ARM core."""
    def __init__(self, firmware, config, trace, stop_at=None, *, sparse_code_hooks=True):
        self.config,self.trace,self.stop_at=config,trace,stop_at
        super().__init__(hardware.cpu_model(config), reset_state=hardware.reset_state(config),
                         trace=trace, native_hooks=config['cpu']['native_hooks'],
                         arm7_unaligned=True, stop_at=stop_at)
        self.model_id=hardware.MODEL_ID
        self.load_image(firmware,base=config['boot']['image_base'],format=config['boot']['format'],loader=Firmware)
        self.cpu.configure_compatibility(
            thumb_bx_pc_policy=config['cpu']['thumb_bx_pc_policy'],
            thumb_bx_pc_sites=[self.firmware.base-self.firmware.payload_offset+offset for offset in config['cpu']['thumb_bx_pc_file_offsets']],
            halfword_policy=config['cpu']['halfword_policy'],
            halfword_sites=[self.firmware.base-self.firmware.payload_offset+offset for offset in config['cpu']['halfword_file_offsets']],
            halfword_ram_ranges=[(config['memory']['ram_base'],config['memory']['ram_size'])],
            instruction_policy=W5200InstructionPolicy())
        self.pending=None
        self.milestones={}
        self.copies=[]
        self.clears=[]
        self.boot_ops_seen=set()
        self.bootstrap_token=0xB0070001
        self.kernel=None
        self.native=None
        self.quanta=0
        self.virtual_ticks=0
        self.host_clock=None
        self.timing_mode="deterministic"
        self.key_baseline=None
        self.key_received_count=0
        self.callbacks=None
        self.resume_guest=False
        self.safe_point_misses=0
        self.safe_point_probes=0
        self.safe_point_steps=0
        self.callbacks_preferred=False
        self.continuation=self.firmware.word(config["boot"]["continuation_offset"])
        self.shared_reads=0
        self.display=Display(config["display"],trace.directory,trace)
        self.audio=W5200Audio(config,trace,trace.directory)
        nv=config["nvram"]
        self.flash=NorFlash(self.firmware.base,self.firmware.data,nv["base"],nv["size"],nv["path"],nv["fresh"],nv["read_only"],trace,sector_size=nv["sector_size"])
        self.flash_restores=[]
        self.flash_restore_hook=None
        self.device_transaction=None
        self.low_bus_writes=0
        self.devices=Devices(config["mmio"],trace,self.context)
        self.map_memory()
        self.uc.hook_add(UC_HOOK_MEM_WRITE,self.image_write,begin=self.firmware.base,end=self.firmware.base+len(self.firmware.data)-1)
        self.uc.hook_add(UC_HOOK_MEM_READ,self.shared_read,begin=0x40000C48,end=0x40000C49)
        base=self.firmware.base-self.firmware.payload_offset
        self.code_base=base
        self.audio.attach(self)
        dsp_poll=(base+0xFFFE9558)&0xFFFFFFFF
        self.uc.hook_add(UC_HOOK_CODE,self.dsp_init_poll,begin=dsp_poll,end=dsp_poll)
        self.uc.hook_add(UC_HOOK_CODE,self.boot_code,begin=base+0x4008,end=base+0x4218)
        self.uc.hook_add(UC_HOOK_CODE,self.hle_hook,begin=0xFFFE0000,end=0xFFFFFFFF)
        hle_return=config["memory"]["hle_base"]
        self.uc.hook_add(UC_HOOK_CODE,self.hle_return,begin=hle_return,end=hle_return)
        # Leave the preceding bootstrap and resident ABI hooks ahead of exact
        # observers, including when an optional diagnostic site overlaps them.
        if sparse_code_hooks:
            self.cpu.native_hooks.enable_sparse_code_hooks(self.uc)
        self.uc.hook_add(UC_HOOK_CODE,self.continuation_hook,begin=self.continuation & ~3,end=self.continuation & ~3)
        for name,address in config["milestones"].items():
            self.uc.hook_add(UC_HOOK_CODE,lambda u,a,s,d,n=name:self.mark(n,pc=a),begin=address-self.firmware.payload_offset,end=address-self.firmware.payload_offset)
        for secondary,key in [(False,"flush"),(True,"secondary_flush")]:
            addr=config["display"][key]-self.firmware.payload_offset
            self.uc.hook_add(UC_HOOK_CODE,lambda u,a,s,d,sec=secondary:self.lcd_flush(sec,a),begin=addr,end=addr)
        self.cpu.branch(config["boot"]["entry"] or (base+config["boot"]["entry_offset"])|int(config["boot"]["thumb"]))
        self.native=NativeRtosObserver(self,detailed=config["diagnostics"]["rtos_detail"])
        self.callbacks=NativeCallbacks(self)
        self.audio_worker=NativeAudioWorker(self)
        self.sim=NativeSimTransport(self,SimCard(config["sim"],trace))
        self.devices.sim=self.sim
        self.at=NativeATConsole(self,transcript_path=trace.directory/"at-transcript.jsonl")
        self.at_interfaces=None
        self.network=NativeLocalNetwork(self)
        self._wap_udp=None
        self._startup_settings = None
        self.battery=NativeBatteryAdc(self)
        self.text_input=NativeTextInput(self)
        if self.firmware.sha256 == W5200_V309_SHA256:
            site = self.code_base + VOICE_MEMO_CONTEXT_LOAD_OFFSET
            self.uc.hook_add(UC_HOOK_CODE, self.voice_memo_context_load, begin=site, end=site)
            site = self.code_base + TIMER_SLOT_LOAD_OFFSET
            self.uc.hook_add(UC_HOOK_CODE, self.check_timer_slot_load, begin=site, end=site)
        self.trace("bootstrap","entry",base=self.firmware.base,code_base=base,size=len(self.firmware.data),sha256=self.firmware.sha256,
                   pc=self.cpu.reg(15),initial_cpsr=self.cpu.initial_cpsr,payload_offset=self.firmware.payload_offset,irq=False,fiq=False)

    def image_write(self,uc,access,address,size,value,data):
        original=self.read(address,size)
        self.flash.write(address,size,value)
        self.flash_restores.append((address,original))
        if self.flash_restore_hook is None:
            following=self.cpu.reg(15)+(2 if self.cpu.cpsr&32 else 4)
            # This one-shot hook is reinstalled for each image store. Keep it
            # outside the bounded table of long-lived native observers.
            self.flash_restore_hook = Uc.hook_add(
                self.uc, UC_HOOK_CODE, self.restore_image, begin=following, end=following)
    def restore_image(self,uc,address,size,data):
        for where,original in self.flash_restores: self.write(where,original)
        self.flash_restores.clear()
        if self.flash_restore_hook is not None:
            self.uc.hook_del(self.flash_restore_hook)
            self.flash_restore_hook=None
    def dsp_init_poll(self,uc,address,size,data):
        # Runtime-proven command ring: producer +0, consumer +6. Only the
        # identified init transaction sub_2A438 may synthesize consumption.
        if self.config["mmio"]["dsp_init_completion"] and self.cpu.reg(14)==self.code_base+0x2A4A1:
            ring=self.u32(0xFEC484)
            producer=self.read(ring,2)
            if self.read(ring+6,2)!=producer:
                self.write(ring+6,producer)
                self.trace("mmio","dsp_init_ring_consumed",ring=ring,index=int.from_bytes(producer,"little"),policy="callsite-scoped synthetic completion",**self.context())
    def lcd_flush(self,secondary,address):
        digest=self.display.capture(self.read,secondary=secondary)
        if not secondary:
            if any(self.display.frames["main"].raw): self.mark("nonblank_frame",pc=address,digest=digest)
            if self.key_baseline and self.key_received_count and digest != self.key_baseline:
                self.mark("frame_after_key",pc=address,digest=digest,baseline=self.key_baseline)
        self.mark("secondary_frame" if secondary else "first_frame",pc=address,digest=digest)
    def shared_read(self,uc,access,address,size,value,data):
        pc=self.cpu.reg(15)
        if self.code_base+0x46490 <= pc < self.code_base+0x464CC:
            self.shared_reads+=1
            if self.config["mmio"]["shared_handshake"] and self.shared_reads==1:
                self.write(address,(0x110).to_bytes(size,"little"))
                self.trace("mmio","synthetic_shared_completion",address=address,width=size,value=0x110,confidence="CONFIRMED predicate; emulator completion policy",**self.context())
            elif self.shared_reads==10 and not self.config["mmio"]["shared_handshake"]:
                self.trace("poll", "shared_handshake_stall", address=address, width=size,
                           iterations=self.shared_reads, **self.context())
                raise Trap("Shared handshake poll: expected 0x110 at 0x40000C48")
    def context(self):
        return {"task":self.kernel.current_id() if self.kernel else (self.native.current_id() if self.native else "bootstrap"),"pc":self.cpu.reg(15)}
    def map_memory(self):
        for region in hardware.memory_regions(self.config,self.firmware):
            self.memory.map(region)
        self.memory.write(self.firmware.base,self.firmware.data)
        if self.config['mmio']['null_text_store'] or self.config['mmio']['null_ringtone_store']:
            self.uc.hook_add(UC_HOOK_MEM_WRITE,self.low_bus_store,begin=0,end=4095)
        nv=self.config['nvram']
        self.map_device(nv['base'],rounded(nv['size']),self.flash,'NOR NVRAM device')
        mmio_pages=set(self.config['mmio']['pages'])
        for start,length in self.config['mmio']['ranges']:
            mmio_pages.update(range(start,start+length,4096))
        for base in sorted(mmio_pages):
            self.map_device(base,4096,self.devices)
    def low_bus_store(self,uc,access,address,size,value,data):
        # TENTATIVE bus policy: the original simple-text wrapper deliberately
        # passes args5/6=NULL, then this exact callee exit performs STRH to 0x1A.
        # No low-address read or instruction-fetch alias is made available.
        pc,sp=self.cpu.reg(15),self.cpu.reg(13)
        matched=(self.config["mmio"]["null_text_store"]
                 and address==0x1A and size==2 and pc==self.code_base+0x13020A
                 and self.cpu.cpsr&0x20 and self.cpu.reg(4)==0)
        if matched:
            try:
                matched=(self.read(pc,2)==b'\x60\x83'
                         and self.u32(sp+36)==self.code_base+0x12FFFD
                         and self.read(sp+40,8)==bytes(8))
            except UcError: matched=False
        if not matched and self.null_ringtone_store(address,size,value):
            self.low_bus_writes+=1
            self.trace("cpu","null_ringtone_store_tolerated",address=address,width=size,value=value,
                       confidence="TENTATIVE",policy="verified ringtone destructor flag store; write-only sink",
                       caller=self.cpu.reg(14),**self.context())
            return
        if not matched:
            self.pending=("trap",f"Unsupported low-address store: {address:#010x}, width={size}, pc={pc:#010x}")
            uc.emu_stop()
            return
        self.low_bus_writes+=1
        self.trace("cpu","null_text_store_tolerated",address=address,width=size,value=value,
                   confidence="TENTATIVE",policy="exact original NULL text-wrapper store; write-only sink",
                   count=self.low_bus_writes,**self.context())
    def null_ringtone_store(self,address,size,value):
        # The native destructor frees/clears its local context before calling
        # the stop helper. Only its expired playing-flag write is tolerated;
        # the helper's native allocation/send of audio-stop 0x1A67 still runs.
        # This is compatibility policy, not a confirmed historical bus alias.
        if not self.config["mmio"]["null_ringtone_store"]: return False
        pc,sp,owner=self.cpu.reg(15),self.cpu.reg(13),self.cpu.reg(4)
        caller=self.code_base+0x1D3D27
        if not (address==0x40C and size==1 and value==0
                and pc==self.code_base+0x1D4170 and self.cpu.cpsr&0x20
                and self.cpu.reg(0)==0x400 and self.cpu.reg(3)==0x400
                and self.cpu.reg(1)==0 and self.cpu.reg(14)==caller):
            return False
        ram=self.config["memory"]["ram_base"]
        end=ram+self.config["memory"]["ram_size"]
        if not (ram<=sp<=end-40 and ram+12<=owner<=end-8): return False
        try:
            return (self.u32(sp+12)==caller and self.u32(sp+36)==0
                    and self.u32(owner+4)==0
                    and self.u32(owner-12)==self.code_base+0x1D3C91
                    and self.read(self.code_base+0x1D3D18,16)==bytes.fromhex(
                        "05a856f6fbf86760059800f01bfa6ae0")
                    and self.read(self.code_base+0x1D415C,54)==bytes.fromhex(
                        "80b582b00c4f69460ccf0cc1002101239b02c01801736a4604210848"
                        "55f69cfb0199402008706946082055f6a7fa02b080bc08bc1847"))
        except UcError:
            return False

    def voice_memo_context_load(self, uc, address, size, data):
        # The original constructor reads its zeroed context field before
        # assigning the native message's context to it at 0x011F3F10.
        if size != 2 or not self.cpu.cpsr & 0x20 or self.cpu.reg(1) != 0:
            return
        allocated, window, payload, message = (self.cpu.reg(r) for r in (0, 4, 5, 7))
        ram = self.config["memory"]["ram_base"]
        end = ram + self.config["memory"]["ram_size"]
        if not (ram <= allocated <= end - 0xE4 and ram <= window <= end - 8
                and ram <= payload <= end - 0x14 and ram <= message <= end - 8):
            return
        if (self.u32(window + 4) != allocated or self.u32(allocated + 0x28) != 0
                or self.u32(message + 4) != payload or self.read(address, 2) != b'\x89\x7b'):
            return
        context = self.u32(payload + 0x10)
        if not ram <= context <= end - 0x0F:
            return
        self.cpu.set_reg(1, context)
        self.trace("cpu", "voice_memo_context_load", address=context + 0x0E, width=1,
                   context_pointer=context, **self.context())

    def check_timer_slot_load(self, uc, address, size, data):
        # V309 reads the free-slot stack with no capacity check. The
        # firmware increments the cursor immediately after this LDRB.
        if size != 2 or self.cpu.reg(1) != TIMER_SLOT_TABLE:
            return
        cursor = self.cpu.reg(0)
        source = TIMER_SLOT_TABLE + cursor
        if cursor < TIMER_SLOT_COUNT:
            slot = self.read(source, 1)[0]
            if slot < TIMER_SLOT_COUNT:
                return
            detail = f'invalid free-slot index {slot} at cursor {cursor}'
        else:
            detail = f'free-slot cursor {cursor} reached the {TIMER_SLOT_COUNT}-slot limit'
        self.trace('timer', 'native_timer_slot_blocked', address=source, width=1,
                   cursor=cursor, detail=detail, **self.context())
        self.pending = ('trap', f'W5200 software timer: {detail} '
                        f'(read {source:#010x}, width=1, pc={address:#010x})')
        uc.emu_stop()

    def boot_code(self,uc,address,size,data):
        if not self.config["boot"]["assertions"]: return
        off=address-self.code_base
        if off==self.config["boot"]["cpsr_offset"]:
            self.assertion("firmware_cpsr_write_reached",self.cpu.reg(0)==0xD3,r0=self.cpu.reg(0))
        elif off==self.config["boot"]["cpsr_offset"]+4:
            self.assertion("firmware_cpsr",self.cpu.cpsr & 0xF00000FF == 0xD3,cpsr=self.cpu.cpsr)
        elif off==0x40A4:
            self.assertion("svc_stack",self.cpu.reg(13)==self.firmware.word(0x4298),sp=self.cpu.reg(13))
        elif off==0x40D4:
            self.assertion("fiq_stack",self.cpu.reg(13)==self.firmware.word(0x42A8),sp=self.cpu.reg(13))
        elif off==0x4218:
            self.validate_bootstrap()
        else:
            # Observe the original unconditional BL at each bootstrap callsite,
            # not every iteration inside the copy/clear helpers. Their R0-R2
            # arguments are already established here; BL changes only LR/PC.
            if self.cpu.cpsr & 0x20: return
            opcode=self.u32(address)
            if opcode & 0xFF000000 != 0xEB000000: return
            displacement=(opcode&0xFFFFFF)<<2
            if displacement&0x2000000: displacement-=0x4000000
            target=(address+8+displacement)&0xFFFFFFFF
            helper=target-self.code_base
            if helper not in (0x4220,0x4234): return
            lr=address+4
            key=(helper,lr)
            if key not in self.boot_ops_seen:
                self.boot_ops_seen.add(key)
                args=[self.cpu.reg(i) for i in range(3)]
                if helper==0x4220: self.copies.append(args)
                else: self.clears.append(args[:2])
                self.trace("bootstrap","copy" if helper==0x4220 else "clear",args=args,lr=lr)
    def validate_bootstrap(self):
        if self.milestones.get("scatterload"): return
        for source,destination,end in self.copies:
            if end>destination:
                self.assertion(f"copy_{destination:08x}",self.read(source,end-destination)==self.read(destination,end-destination),source=source,end=end)
        for start,end in self.clears:
            if end>start:
                self.assertion(f"clear_{start:08x}",not any(self.read(start,end-start)),end=end)
        expected=[0xEA008FFE,0xEA000005,0xEA00000C,0xEA000013,0xEA00001A,0xEA000021,0xEA000028,0xEA0013DD]
        words=list(struct.unpack("<8I",self.read(0xFE0008-self.firmware.payload_offset,32)))
        self.assertion("vectors",words==expected,words=words)
        displacement=(words[0]&0xFFFFFF)<<2
        if displacement&0x2000000: displacement-=0x4000000
        self.assertion("reset_vector",0xFE0010-self.firmware.payload_offset+displacement==self.code_base+0x4008)
        self.mark("scatterload")
    def continuation_hook(self,uc,address,size,data):
        self.mark("continuation",pc=address,pointer=self.continuation,cpsr=self.cpu.cpsr)
    def hle_hook(self,uc,address,size,data):
        self.pending=("hle",address)
        uc.emu_stop()
    def hle_return(self,uc,address,size,data):
        self.pending=("task_return",address) if self.kernel else ("trap","Unexpected HLE task return")
        uc.emu_stop()
    def dispatch_hle(self,address):
        args=[self.cpu.reg(i) for i in range(4)]
        self.trace("hle","call",target=address,lr=self.cpu.reg(14),args=args,sp=self.cpu.reg(13),cpsr=self.cpu.cpsr,**self.context())
        if address==0xFFFEC2B4 and self.cpu.reg(14)==self.code_base+0x40D8:
            self.cpu.return_call(self.bootstrap_token)
            self.mark("bootstrap_producer")
        elif address==0xFFFEC1E4 and self.cpu.reg(14)==self.code_base+0x40DC:
            self.assertion("bootstrap_token",args[0]==self.bootstrap_token)
            self.cpu.return_call(0)
            self.mark("bootstrap_pair")
        else:
            if self.kernel is None:
                if self.callbacks.active: raise Trap("External HLE entry during a native callback is unsupported")
                self.kernel=Kernel(self)
            self.kernel.dispatch(address)
    def native_message_received(self,task,message):
        if task==64 and message and message.get('source')==61:
            if message['event']==0x3403 and message['payload_length']==264:
                self.sim.firmware_ready=True
                self.mark('sim_ready',message=message)
                self.trace('sim','firmware_ready',message=message)
            elif message['event']==0x3405 and message['payload_length']==4 and message.get('payload_prefix','').startswith('3d'):
                self.sim.firmware_ready=False
                self.trace('sim','firmware_not_ready',message=message)
        if task==64 and message and message['event']==self.config['input']['message_id']:
            self.key_received_count+=1
            frame=self.display.frames.get("main")
            if frame: self.key_baseline=frame.digest
            self.mark("key_received",message=message)
            self.trace("key","gui_received_key",message=message,count=self.key_received_count)
    def queue_key(self,code,action,physical):
        self.trace("key","host_transition",code=code,action=action,physical=physical,quanta=self.quanta)
        self.audio.key(code,action)
        self.callbacks.queue_key(code,action,physical)
    def set_option(self,path,value):
        """Apply the bounded host settings exposed by the Emulation menu."""
        if path == 'display.scale':
            validate_scale(value)
        elif path == 'input.numpad_arrangement':
            validate_numpad_arrangement(value)
        elif path in ('display.show_secondary','input.allow_any'):
            if type(value) is not bool: raise ValueError(f'{path} must be a boolean')
        else:
            raise ValueError(f'Unsupported live setting: {path}')
        section,field=path.split('.')
        self.config[section][field]=value
        if section == 'display': self.display.config[field]=value
        if path == 'input.allow_any' and not value: self.text_input.cancel_pending()
        self.trace('host','setting_changed',path=path,value=value)

    def _timer_ready(self):
        if self.callbacks._safe_context() is None:return False
        semaphore=self.u32(0x080C9994)
        return bool(semaphore and self.native._read(semaphore+0x13,1)==b'\x53')

    def _run_safe_point_probe(self):
        # Sample consecutive guest instructions inside one ordinary quantum.
        # A fixed quantum can repeatedly end inside a native critical section;
        # these bounded retries wait for the original code to leave it. Host
        # input, virtual time and quantum budgets advance only in the outer loop.
        while self.safe_point_steps:
            self.cpu.run(1)
            self.safe_point_steps-=1
            if self.flash_restores:
                self.restore_image(self.uc,self.cpu.reg(15),0,None)
            if self.pending:
                break
            if self.callbacks._safe_context() is not None:
                self.safe_point_steps=0
                break

    def _poll_window(self, ui):
        for event in ui.poll(): self.queue_key(*event)
        while getattr(ui,"host_commands",None):
            command=ui.host_commands.popleft()
            if command=="sim_toggle": self.sim.set_inserted(not self.sim.card.inserted)
            elif command=='internet_toggle': return 'internet_toggle_requested'
            elif isinstance(command, tuple) and command[0] == 'select_state_slot':
                ui.apply_state_slot_selection(command[1])
            elif isinstance(command, tuple) and command[0] == 'optimization_apply':
                ui._optimization_request = command[1]
                return 'optimization_apply_requested'
            elif isinstance(command,tuple) and command[0] in (
                    'reset','delete_nvram','import_nvram','export_nvram',
                    'save_state','load_state','next_state_slot'):
                return command[0]+'_requested'
            elif isinstance(command,tuple) and command[0]=='set_option':
                self.set_option(command[1],command[2])
            elif isinstance(command,tuple) and command[0]=='text_input':
                result=self.text_input.queue_text(command[1])
                if result['rejected'] and hasattr(ui,'set_notice'):
                    ui.set_notice(result['rejected'][0]['reason'])
        ui.set_sim_state(self.sim.card.inserted,self.sim.card.operator_name)
        if ui.closed: return "window_closed"

    def _run_window_quantum(self, quantum, ui):
        # Yield to SDL inside the configured quantum. Native callback
        # admission, clock updates and quantum counts stay in the outer loop.
        poll_at = monotonic() + WINDOW_POLL_INTERVAL
        while quantum > WINDOW_CPU_SLICE:
            self.cpu.run(WINDOW_CPU_SLICE)
            if self.pending or self.cpu.last_stop_reason is not None:
                return
            quantum -= WINDOW_CPU_SLICE
            now = monotonic()
            if now >= poll_at:
                action = self._poll_window(ui)
                if action:
                    return action
                ui.present()
                poll_at = now + WINDOW_POLL_INTERVAL
        self.cpu.run(quantum)

    def run(self,max_quanta=None,ui=None,input_script=None,realtime=False):
        limit=self.config["scheduler"]["max_quanta"] if max_quanta is None else max_quanta
        if limit<0: raise ValueError("max_quanta must be nonnegative; zero means until closed")
        count=0
        window_slicing=ui is not None and not limit
        self.timing_mode="realtime" if realtime else "deterministic"
        if realtime and (self.host_clock is None or self.host_clock.tick_hz!=self.config["timer"]["tick_hz"]):
            self.host_clock=HostTickClock(self.config["timer"]["tick_hz"])
        while not limit or count<limit:
            self.pending=None
            if ui:
                action=self._poll_window(ui)
                if action: return action
            if getattr(self,'at_interfaces',None) is not None:
                self.at_interfaces.poll()
            if self._wap_udp is not None:
                self._wap_udp.advance()
            if input_script: input_script.deliver(self)
            timer=self.config["timer"]
            delta=0
            if timer["enabled"]:
                if realtime:
                    delta=self.host_clock.advance(ready=self.host_clock.armed or self._timer_ready())
                elif self.quanta and self.quanta%timer["quanta_per_tick"]==0:
                    delta=1
            if delta:
                self.virtual_ticks+=delta
                self.callbacks.queue_tick(delta)
            probe_safe_point=False
            if not self.kernel:
                if self.resume_guest: self.resume_guest=False
                elif not self.audio_worker.active and not self.text_input.active and not self.audio.score_device.active:
                    # A device handler may wake another task before it returns.
                    # The identified audio wait and native timer must still run
                    # while the original SIM service is suspended on that task.
                    if not self.audio_worker.maybe_start():
                        started=False
                        if not (self.callbacks.active or self.sim.active or self.at.active or self.network.active):
                            started=self.audio.score_device.maybe_start()
                        if not started: started=self.text_input.maybe_start()
                        # Share admission between device traffic and native
                        # time/input. A continuously readable AT endpoint must
                        # not indefinitely postpone queued ticks and keys.
                        if not started and self.callbacks_preferred and not self.at.active and not self.network.active:
                            started=self.callbacks.maybe_start()
                            if started: self.callbacks_preferred=False
                        if not started and not self.sim.active and not self.at.active and not self.network.active:
                            started=self.sim.maybe_start() or self.network.maybe_start() or self.at.maybe_start()
                            if started: self.callbacks_preferred=True
                        if not started and not self.at.active and not self.network.active:
                            started=self.callbacks.maybe_start()
                            if started: self.callbacks_preferred=False
                        busy=(self.callbacks.active or self.sim.active or self.at.active or self.network.active or self.text_input.active or self.audio.score_device.active)
                        waiting=(self.audio.score_device.pending_completion or self.callbacks.queue or self.at.has_pending_input or self.network.pending or self.text_input.pending or self.sim.pending_presence is not None)
                        if waiting and not started and not busy:
                            self.safe_point_misses+=1
                            if self.safe_point_steps:
                                probe_safe_point=True
                            elif self.safe_point_misses>=8:
                                probe_safe_point=True
                                self.safe_point_misses=0
                                self.safe_point_steps=min(256,self.config['scheduler']['quantum'])
                                self.safe_point_probes+=1
                                self.trace('task','safe_point_sampling_probe',quanta=self.quanta)
                        else:
                            self.safe_point_misses=0
                            self.safe_point_steps=0
            elif self.kernel.idle: raise Trap("All HLE tasks blocked; inspect kernel wait dependencies")
            window_action=None
            try:
                quantum=self.config["scheduler"]["quantum"]
                if realtime and self.host_clock.armed:
                    # Revisit elapsed time and callback admission between
                    # shorter slices once the original software timer is live.
                    quantum=min(quantum,self.config["scheduler"]["realtime_quantum"])
                if (self.sim.active and self.sim.active["kind"] in ("rx","tx")) or self.sim.pending_tx or self.sim.card.rx:
                    quantum=min(quantum,self.config["sim"]["service_quantum"])
                if realtime and self.milestones.get('task64_created') and self.callbacks.key_work_pending:
                    # Give the guest time to resume after each callback, then
                    # check admission again before a full idle quantum delays
                    # the next key edge and any ticks queued alongside it.
                    quantum=min(quantum,REALTIME_KEY_SERVICE_QUANTUM)
                if probe_safe_point: self._run_safe_point_probe()
                elif window_slicing and quantum > WINDOW_CPU_SLICE:
                    window_action=self._run_window_quantum(quantum,ui)
                else: self.cpu.run(quantum)
            except UcError as e:
                raise Trap(f"CPU {e}: {self.pending}; {self.cpu.snapshot()}") from e
            if self.flash_restores: self.restore_image(self.uc,self.cpu.reg(15),0,None)
            if window_action: return window_action
            self.quanta+=1
            count+=1
            if self.pending:
                kind,value=self.pending
                if kind=="hle": self.dispatch_hle(value)
                elif kind=="callback_return":
                    self.callbacks.on_return()
                    self.resume_guest=True
                elif kind=="score_return":
                    self.audio.score_device.on_return()
                    self.resume_guest=True
                elif kind=="audio_return":
                    self.audio_worker.on_return()
                    self.resume_guest=True
                elif kind=="sim_return":
                    self.sim.on_return()
                    self.resume_guest=True
                elif kind=="at_return":
                    if self.at.on_return(): self.resume_guest=True
                elif kind=="network_return":
                    if self.network.on_return(): self.resume_guest=True
                elif kind=="text_ready": pass
                elif kind=="text_return":
                    self.text_input.on_return()
                    self.resume_guest=True
                elif kind=="task_return": self.kernel.terminate_current()
                elif kind=="stop": return value
                else: raise Trap(value)
            if self.pending and self.pending[0]=="stop": return self.pending[1]
            if self.kernel and self.kernel.engaged: self.kernel.after_quantum()
            if ui: ui.present()
        return "budget_exhausted"
    def snapshot(self,reason):
        folder=self.trace.directory
        state=dict(reason=reason,cpu=self.cpu.snapshot(),firmware_sha256=self.firmware.sha256,
                   firmware_path=str(self.firmware.path),config=self.config,milestones=self.milestones,
                   recent_blocks=list(self.recent_blocks),recent_events=list(self.trace.recent),quanta=self.quanta)
        state["model"]=dict(id=self.model_id,hardware=self.hardware_snapshot())
        state["native_rtos"]=self.native.snapshot() if self.native else None
        state["callbacks"]=self.callbacks.snapshot() if self.callbacks else None
        state["sim"]=self.sim.snapshot()
        state["network"]=self.network.snapshot()
        if self._wap_udp is not None:
            state['wap_udp']=self._wap_udp.snapshot()
        state["battery"]=self.battery.snapshot()
        state["audio"]=self.audio.snapshot()
        state["at"]=self.at.snapshot()
        state["text_input"]=self.text_input.snapshot()
        state["low_bus_writes"]=self.low_bus_writes
        state["audio_worker"]=self.audio_worker.snapshot()
        state["virtual_ticks"]=self.virtual_ticks
        state["timing"]={"mode":self.timing_mode,"host_clock":self.host_clock.snapshot() if self.host_clock else None}
        state["kernel"]=self.kernel.snapshot() if self.kernel else None
        state["trace_suppressed"]=dict(self.trace.suppressed)
        state["flash"]={"state":self.flash.state,"pending":self.flash.pending,"dirty":self.flash.dirty,
                        "read_only":self.flash.read_only,"path":str(self.flash.path),"restores_pending":len(self.flash_restores)}
        (folder/"nvram.bin").write_bytes(self.flash.data)
        state["devices"]={"shadow":{hex(k):v for k,v in self.devices.shadow.items()},
                          "clock_pending":self.devices.clock_pending,"rtc_pending":self.devices.rtc_pending,
                          "rtc_control":self.devices.rtc_control,"index":self.devices.index,
                          "index_values":self.devices.index_values,"index_response":self.devices.index_response,
                          "rx":list(self.devices.rx),"recent_writes":list(self.devices.writes)}
        state["safe_point_sampling"]={"deferred_quanta":self.safe_point_misses,
                                      "probes":self.safe_point_probes,
                                      "probe_steps_remaining":self.safe_point_steps}
        state["native_hooks"]=self.cpu.native_hooks.snapshot()
        state["cpu_compatibility"]=self.cpu.compatibility_snapshot()
        state["display"]={"counts":self.display.counts,"changed":self.display.changed}
        for base,size,kind in self.regions:
            if "RAM" in kind or "aperture" in kind:
                (folder/f"ram-{base:08x}.bin").write_bytes(self.read(base,size))
        (folder/"snapshot.json").write_text(json.dumps(state,indent=2),encoding="utf8")
