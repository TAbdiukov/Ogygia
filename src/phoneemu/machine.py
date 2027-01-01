"""Reusable CPU, image and memory-bus lifetime; no phone/RTOS assumptions.

A model can subclass this core for its peripherals and scheduling, or execute
bounded bare firmware directly. CPU power-on state exists before image parsing;
loading bytes never performs guest bootstrap/scatterloading on the host.
"""
from collections import deque
from unicorn import (UC_HOOK_MEM_INVALID, UC_HOOK_MEM_WRITE, UC_HOOK_BLOCK,
                     UC_PROT_ALL, UC_MEM_READ, UC_MEM_READ_UNMAPPED,
                     UC_MEM_READ_PROT, UcError)
from .cpu import CPUModel, ResetState, UnicornCPU
from .errors import Trap
from .firmware import load_firmware
from .memory import AddressSpace, MemoryRegion, permissions, rounded


class CoreMachine:
    def __init__(self, cpu_model=None, *, reset_state=None, trace=None,
                 native_hooks='auto', arm7_unaligned=None, stop_at=None,
                 grouped_pending_hooks=False, sparse_code_hooks=False,
                 callback_barriers=False):
        if type(grouped_pending_hooks) is not bool:
            raise ValueError('grouped_pending_hooks must be boolean')
        if type(sparse_code_hooks) is not bool:
            raise ValueError('sparse_code_hooks must be boolean')
        if type(callback_barriers) is not bool:
            raise ValueError('callback_barriers must be boolean')
        self.trace = trace or (lambda *args, **kwargs: None)
        self.stop_at = stop_at
        self.pending = None
        self.milestones = {}
        self.quanta = 0
        self.device_transaction = None
        self.firmware = None
        self.cpu = UnicornCPU(cpu_model or CPUModel(), reset_state=reset_state,
                              trace=self.trace, native_hooks=native_hooks,
                              arm7_unaligned=arm7_unaligned)
        self.uc = self.cpu.uc
        if callback_barriers:
            self.cpu.native_hooks._install_callback_router(self.uc)
        # A model explicitly chooses all pending consumers before subsequent
        # code observers. Default cores retain individual registration order.
        if grouped_pending_hooks:
            self.cpu.native_hooks.enable_pending_code_group(self.uc, chain_sparse=sparse_code_hooks)
        if sparse_code_hooks:
            self.cpu.native_hooks.enable_sparse_code_hooks(self.uc, chain_pending=grouped_pending_hooks)
        self.memory = AddressSpace(self.cpu, self.trace, padding_handler=self.padding_access)
        self.regions = self.memory.regions  # Historical snapshot/observer contract.
        self.recent_blocks = deque(maxlen=32)
        self.uc.hook_add(UC_HOOK_MEM_INVALID, self.invalid)
        history = self.cpu.native_hooks.block_history(self.uc)
        if history is None:
            self.uc.hook_add(UC_HOOK_BLOCK, self.block)
        else:
            self.recent_blocks = history

    def load_image(self, path, *, base=None, format='auto', loader=load_firmware):
        """Parse after reset; a model explicitly selects its file convention."""
        if self.firmware is not None:
            raise ValueError('A core owns one loaded image; construct a new core for another boot')
        self.firmware = loader(path, base=base, format=format)
        return self.firmware

    def map_image(self, *, permissions='rx', name='firmware image'):
        if self.firmware is None:
            raise ValueError('Load an image before mapping it')
        region = MemoryRegion(self.firmware.base, len(self.firmware.data), name, permissions)
        self.memory.map(region)
        self.memory.write(region.base, self.firmware.data)
        return region

    def map_region(self, base, size, kind, perms=UC_PROT_ALL, poison=None):
        if type(perms) is not int or not 0 < perms <= UC_PROT_ALL:
            raise ValueError('Memory permissions must contain read, write or execute bits')
        letters = ''.join(letter for letter, bit in [('r', 1), ('w', 2), ('x', 4)] if perms & bit)
        return self.memory.map(MemoryRegion(base, size, kind, letters, poison))

    def map_device(self, base, size, device, name='MMIO', *, mapper=None,
                   board_callbacks=False, native_fragments=False):
        """Keep architectural STR width despite backend MMIO fragmentation.

        A board may explicitly assert that these callbacks cannot mutate the
        clock/latch/routing/trace policies protected by its native observers.
        Default device and external callbacks retain conservative barriers.
        """
        if type(board_callbacks) is not bool:
            raise ValueError('Device board callback selection must be boolean')
        if type(native_fragments) is not bool:
            raise ValueError('Device native fragment selection must be boolean')
        reader = lambda uc, offset, width, data: self.device_read(device, base+offset, width)
        mapped = lambda uc, offset, width, value, data: self.mapped_write(device, base+offset, width, value)
        writer = lambda uc, access, address, width, value, data: (
            self.bus_write(device, address, width, value) if base <= address < base+size else None)
        if board_callbacks:
            for callback in (reader, mapped, writer):
                callback._phoneemu_callback_kind = 'board'
        handle = self.memory.map_device(base, size, name,
                                        reader, mapped, mapper=mapper)
        if native_fragments and getattr(handle, 'fragment_transport_available', False):
            transaction = self._shared_transactions()
            self._native_transaction_devices[id(device)] = device
            handle.install_fragment_transport(transaction, id(device))
        # An explicitly selected mapper may pair a native architectural-store
        # observer with its mapped fragment callback. Ordinary devices retain
        # the original width-preserving Python observer without this protocol.
        install = getattr(handle, 'install_write_hook', None)
        if callable(install):
            install(writer, begin=base, end=base + size - 1)
        else:
            self.uc.hook_add(UC_HOOK_MEM_WRITE, writer, begin=base, end=base + size - 1)
        return handle

    @property
    def device_transaction(self):
        state = getattr(self, '_native_transaction_state', None)
        if state is None or state.mode == 2:
            return self.__dict__.get('device_transaction')
        value = (None if state.mode == 0 else
                 (self._native_transaction_devices[state.device], state.next, state.end))
        self.__dict__['device_transaction'] = value
        return value

    @device_transaction.setter
    def device_transaction(self, value):
        self.__dict__['device_transaction'] = value
        state = getattr(self, '_native_transaction_state', None)
        if state is None:
            return
        # Unrepresentable/malformed observer assignments retain the original
        # Python unpacking/comparison behavior on their next mapped callback.
        state.mode = 2
        if value is None:
            state.mode = 0
        elif (type(value) is tuple and len(value) == 3
                and all(type(bound) is int and 0 <= bound <= 0xFFFFFFFFFFFFFFFF
                        for bound in value[1:])):
            device, next_address, end = value
            token = id(device)
            self._native_transaction_devices[token] = device
            state.device, state.next, state.end = token, next_address, end
            state.mode = 1

    def _shared_transactions(self):
        state = getattr(self, '_native_transaction_state', None)
        if state is None:
            from .native_hooks import MMIOTransactionState
            self._native_transaction_state = state = MMIOTransactionState()
            self._native_transaction_devices = {}
            self.device_transaction = self.__dict__.get('device_transaction')
        return state

    def context(self):
        return {'pc': self.cpu.reg(15)}

    def read(self, address, size):
        return self.memory.read(address, size)

    def write(self, address, data):
        self.memory.write(address, data)

    def u32(self, address):
        return int.from_bytes(self.read(address, 4), self.cpu.model.endianness)

    def w32(self, address, value):
        self.write(address, (value & 0xffffffff).to_bytes(4, self.cpu.model.endianness))

    def run(self, max_quanta=1, *, quantum=100000):
        """Bounded bare-machine execution; model subclasses own RTOS/timer loops."""
        if type(max_quanta) is not int or max_quanta <= 0 or type(quantum) is not int or quantum <= 0:
            raise ValueError('Bare-machine execution requires positive quantum and run budgets')
        for _ in range(max_quanta):
            self.pending = None
            try:
                self.cpu.run(quantum)
            except UcError as error:
                raise Trap(f'CPU {error}: {self.pending}; {self.cpu.snapshot()}') from error
            self.quanta += 1
            if self.pending:
                kind, value = self.pending
                if kind == 'stop':
                    return value
                raise Trap(value)
        return 'budget_exhausted'

    def hardware_snapshot(self):
        from dataclasses import asdict
        return dict(cpu=asdict(self.cpu.model), reset=asdict(self.cpu.reset_state),
                    backend=asdict(self.cpu.capabilities), memory=self.memory.snapshot())

    def padding_access(self,uc,access,address,size,value,data):
        if self.cpu.suppress_mmio_read and access==UC_MEM_READ: return
        self.pending=("trap",f"Access beyond confirmed region into page padding: {address:#010x}, width={size}")
        self.trace("cpu","unconfirmed_page_padding",address=address,width=size,access=access,**self.context())
        uc.emu_stop()

    def bus_write(self,device,address,size,value):
        # Unicorn reports the original STR/STRH width here, before mmio_map
        # splits unaligned transactions. Dispatch once at that original width.
        if self.device_transaction is not None:
            self.pending=("trap","Unfinished MMIO write transaction")
            self.uc.emu_stop()
            return
        self.device_transaction=(device,address,address+size)
        self.device_write(device,address,size,value)

    def mapped_write(self,device,address,size,value):
        transaction=self.device_transaction
        if transaction is None:
            # Direct host memory access has no architectural instruction hook.
            self.device_write(device,address,size,value)
            return
        expected,next_address,end=transaction
        if device is not expected or address!=next_address or address+size>end:
            self.pending=("trap","Unicorn MMIO write fragments do not match the architectural store")
            self.uc.emu_stop()
            return
        self.device_transaction=None if address+size==end else (device,address+size,end)

    def device_read(self,device,address,size):
        if self.cpu.suppress_mmio_read: return 0
        try: return device.read(address,size)
        except Trap as error:
            self.pending=("trap",str(error))
            self.uc.emu_stop()
            return 0  # Callback ABI only; guest execution is stopped and traps.

    def device_write(self,device,address,size,value):
        try: device.write(address,size,value)
        except Trap as error:
            self.pending=("trap",str(error))
            self.uc.emu_stop()

    def block(self,uc,address,size,data): self.recent_blocks.append([address,size])

    def invalid(self,uc,access,address,size,value,data):
        if self.cpu.suppress_mmio_read and access in (UC_MEM_READ_UNMAPPED,UC_MEM_READ_PROT): return False
        self.pending=("trap",f"Unmapped/protected access={access} addr={address:#010x} width={size} value={value:#x}")
        self.trace("cpu","invalid",access=access,address=address,width=size,value=value,**self.context())
        return False

    def mark(self,name,**fields):
        if name not in self.milestones:
            self.milestones[name]=True
            self.trace("assertion","milestone",name=name,passed=True,**fields)
            if self.stop_at==name: self.pending=("stop",name); self.uc.emu_stop()

    def assertion(self,name,ok,**fields):
        self.trace("assertion",name,passed=bool(ok),**fields)
        if not ok: raise Trap(f"Assertion failed: {name}")
        self.milestones[name]=True
