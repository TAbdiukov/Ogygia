"""Passive OT-756 startup and storage notices; no saved state."""
from hashlib import sha256
from weakref import WeakKeyDictionary,ref

from unicorn import UC_HOOK_CODE

from .lcd import HEIGHT, WIDTH
from .storage_status import read_queue_length
from .view_names import format_view

HOME_27,HOME_28,RETURN=0x03D8EA06,0x03D91C30,0x03DF4350
HOME_INITIALIZERS={HOME_27:27,HOME_28:28}
CODE=((HOME_27,0x17C,'0c3d34342a11f05fcf4f0063a3a390fd3edfa5512d2f40c0ad0a2d8a4d4a85f4'),
      (HOME_28,0xA8,'9f6a4f60e1484dcf2b4eef0024738d2663a04b486b3fb0de37426ae6da3075f2'),
      (0x03DF433C,0x16,'7ea47e2d61705d8008b47345f3e49bec65e96b77761758fe82161ca1e995d5cb'))
_REPORTERS=WeakKeyDictionary()
BOOT_QUANTA_ESTIMATE=70000
POST_HOME_QUANTA_ESTIMATE = 20000
POST_HOME_EXTRA_QUANTA = 40000
REPORT_STEP = 5000
QUEUE_SAMPLE_QUANTA = 128
CAMERA_SAMPLE_QUANTA = 32
CAMERA_STAGE = 'Camera startup animation stage reached'
# High four bits per channel at the original camera artwork's background,
# lens and body. Both native RGB565 and RGB666 carry these same color bits.
CAMERA_PIXELS = (
    (8, 8, 0xF00), (84, 48, 0xB88), (36, 67, 0xA77), (50, 70, 0xFBB),
    (28, 82, 0x632), (95, 86, 0xB88), (69, 105, 0x854), (104, 116, 0xF00),
    (20, 149, 0x600),
)


def _get(machine):
    try:return _REPORTERS.get(machine)
    except TypeError:return None


def _ram(m,address,size):
    from phoneemu.memory import AddressSpace,MemoryRegion
    if (type(address)is not int or type(size)is not int or not 0<size<=256
            or type(m.memory)is not AddressSpace
            or getattr(m.memory.read,'__func__',None)is not AddressSpace.read
            or not any(a<=address<address+size<=b for a,b in
                       ((0x1000,0x60000),(0x03000000,0x033CEBB8)))
            or sum(type(r)is MemoryRegion and r.base<=address<address+size<=r.base+r.size
                   and 'r'in r.permissions and 'w'in r.permissions for r in m.memory.descriptors)!=1):
        raise ValueError('Progress observation is outside ordinary owned RAM')
    return m.memory.read(address,size)


def _word(m,address,size=4):return int.from_bytes(_ram(m,address,size),'little')


def _owner(m):
    capacity,count,current=(_word(m,p,1)for p in(0x032A6959,0x032A695A,0x032A695B))
    if capacity!=12 or not 0<count<=12:raise ValueError('Native roots not initialized')
    resident=list(_ram(m,0x032A694D,count))
    if len(set(resident))!=count or any(i>=12 for i in resident)or current not in resident:
        raise ValueError('Native root membership unavailable')
    raw=_ram(m,0x032A680C+24*current,24)
    words=[int.from_bytes(raw[i:i+4],'little')for i in range(0,24,4)]
    for pointer in words[1:]:
        if pointer&3:raise ValueError('Unaligned native root')
        _ram(m,pointer,8)
    bindings=[_word(m,p)for p in(0x032A695C,0x032A6960,0x032A6964,0x032A6968)]
    if bindings!=[words[4],words[5],words[3],words[2]]:
        raise ValueError('Native root bindings unavailable')
    return current,words


def _camera_visible(lcd):
    if (lcd.gram_written_count != WIDTH * HEIGHT or lcd.projection_issue is not None
            or lcd.pending_sample is not None):
        return False
    for x, y, expected in CAMERA_PIXELS:
        index = y * WIDTH + x
        sample, fmt = lcd.gram_pixels[index], lcd.gram_formats[index]
        if fmt == 16:
            color = ((sample >> 4) & 0xF00) | ((sample >> 3) & 0x0F0) | ((sample >> 1) & 0x00F)
        elif fmt == 18:
            color = ((sample >> 6) & 0xF00) | ((sample >> 4) & 0x0F0) | ((sample >> 2) & 0x00F)
        else:
            return False
        if color != expected:
            return False
    return True


class BootProgress:
    def __init__(self,machine,emit,set_status=None):
        self.machine=ref(machine);self.emit=emit;self.hooks={}
        self.set_status = set_status
        self.camera=False;self.entry=None;self.returned=None
        self.next_camera_check = 0
        self.last_lcd_writes = None
        self.home_at = None
        self.next_queue_check = self.next_storage_step = 0
        self.last_step=machine.quanta//REPORT_STEP;self.next_owner_check=0
        self.failed=None;self.closed=False

    def _notice(self, message, *, window_text=None):
        if self.emit is not None:
            try:
                self.emit('[OT756] ' + message)
            except Exception:
                self.emit = None
        if self.set_status is not None:
            try:
                self.set_status(window_text or message)
            except Exception:
                self.set_status = None
        if self.emit is None and self.set_status is None:
            self.close()

    def _code(self,m):
        from .firmware import IMAGE_SHA256
        if m.firmware.sha256!=IMAGE_SHA256 or type(m.firmware.data)is not bytes:
            raise ValueError('Progress requires the supported immutable firmware')
        for address,size,digest in CODE:
            raw=m.firmware.data[address-0x03000000:address-0x03000000+size]
            if sha256(raw).hexdigest()!=digest or m.memory.read(address,size)!=raw:
                raise ValueError('Original startup-stage code differs')

    def install(self):
        m=self.machine();self._code(m)
        try:
            for pc in(*HOME_INITIALIZERS,RETURN):
                self.hooks[pc]=m.uc.hook_add(UC_HOOK_CODE,self._capture,begin=pc,end=pc)
        except Exception:
            self.close();raise

    def _capture(self,uc,pc,width,data):
        m=self.machine()
        if m is None or self.closed or self.failed is not None:return
        try:
            if self.home_at is not None:return
            if pc==RETURN and self.entry is None:return
            if width!=2 or m.cpu.reg(15)!=pc or m.cpu.cpsr&0x3F!=0x33:return
            tcb=_word(m,0x2D30)
            if not 0x1A3C<=tcb<0x26BC or(tcb-0x1A3C)%64:return
            base,size=_word(m,tcb+0x18),_word(m,tcb+0x1C)
            sp=m.cpu.reg(13)
            if (not 0<size<=0x100000 or base&3 or sp&3 or not base<=sp<sp+8<=base+size
                    or not any(a<=base<base+size<=b for a,b in
                               ((0x1000,0x60000),(0x03000000,0x033CEBB8)))
                    or m.cpu.reg(10)!=base):return
            _ram(m,sp,8)
            if _word(m,base)!=0x03E3D585:return
            try:current,words=_owner(m)
            except ValueError:return
            if pc in HOME_INITIALIZERS:
                self.entry=None
                target=pc|1
                if m.cpu.reg(4)==target and m.cpu.reg(14)==RETURN+1:
                    self.entry=dict(tcb=tcb,base=base,sp=sp,target=target,view_id=HOME_INITIALIZERS[pc],
                                    current=current,context=words[3],view=words[5])
            else:
                e=self.entry
                if (tcb==e['tcb']and base==e['base']and sp==e['sp']and m.cpu.reg(4)==e['target']
                        and current==e['current']and words[3]==e['context']and words[5]==e['view']):
                    self.returned=dict(e)
                    self.entry=None
        except Exception as error:self.failed=str(error)

    def _home_ready(self, m):
        try:
            current, words = _owner(m)
        except ValueError:
            return False
        count = _word(m, 0x032A69B0, 1)
        active = list(_ram(m, 0x032A69A4, count)) if 0 < count <= 12 else []
        # DF3FD8 selects the view by this halfword. The adjacent bytes
        # describe the route to the view and can vary during startup.
        return (bool(active) and len(set(active)) == len(active) and all(i < 12 for i in active)
                and active[-1] == current == self.returned['current']
                and words[3] == self.returned['context'] and words[5] == self.returned['view']
                and _word(m, words[1], 2) == self.returned['view_id'])

    def after_epoch(self):
        m=self.machine()
        if m is None or self.closed:return
        try:
            if self.failed is not None:
                self._notice('Boot progress reporting unavailable: '+self.failed)
                self.close();return
            q=m.quanta
            if self.home_at is not None:
                self._after_home(m, q)
                return
            if not self.camera and q >= self.next_camera_check:
                self.next_camera_check = q + CAMERA_SAMPLE_QUANTA
                lcd = m.board.lcd
                if lcd.gram_pixel_writes != self.last_lcd_writes:
                    self.last_lcd_writes = lcd.gram_pixel_writes
                    if _camera_visible(lcd):
                        self.camera = True
                        self._notice(CAMERA_STAGE)
                if self.closed:return
            if self.returned is not None and q>=self.next_owner_check:
                self.next_owner_check=q+500
                if self._home_ready(m):
                    self.home_at = q
                    self.next_queue_check = q + 1
                    self.next_storage_step = q + 1
                    self._close_hooks()
                    self._notice('Native Home initialization stage reached: '
                                 + format_view(self.returned['view_id']))
                    self._notice(f'Post-Home storage expected: {POST_HOME_QUANTA_ESTIMATE} quanta; '
                                 f'extended work adds {POST_HOME_EXTRA_QUANTA} '
                                 f'({POST_HOME_QUANTA_ESTIMATE + POST_HOME_EXTRA_QUANTA} total)')
                    return
            if (REPORT_STEP <= q <= BOOT_QUANTA_ESTIMATE and q % REPORT_STEP == 0
                    and q // REPORT_STEP > self.last_step):
                self.last_step = q // REPORT_STEP
                quanta = f'{q}/~{BOOT_QUANTA_ESTIMATE} quanta'
                self._notice(f'Boot progress: {quanta}',
                             window_text=f'{CAMERA_STAGE} · {quanta}' if self.camera else None)
        except Exception as error:
            self.failed=str(error)

    def _after_home(self, machine, quanta):
        if quanta < self.next_queue_check and quanta < self.next_storage_step:
            return
        queue = read_queue_length(machine.read)
        self.next_queue_check = quanta + QUEUE_SAMPLE_QUANTA
        expected = self.home_at + POST_HOME_QUANTA_ESTIMATE
        extended = quanta > expected
        if extended:
            expected += POST_HOME_EXTRA_QUANTA
        if queue == 0:
            self._notice(f'Post-Home storage queue empty ({quanta} quanta)')
            self.close()
        elif quanta >= self.next_storage_step:
            self.next_storage_step = (quanta // REPORT_STEP + 1) * REPORT_STEP
            count = 'unavailable' if queue is None else str(queue)
            phase = 'Extended Post-Home storage' if extended else 'Post-Home storage'
            self._notice(f'{phase}: {quanta}/~{expected} quanta · queue {count}')

    def _close_hooks(self):
        m = self.machine()
        for hook in self.hooks.values():
            try:
                if m is not None:
                    m.uc.hook_del(hook)
            except Exception:
                pass  # Optional presentation must never stop the guest.
        self.hooks.clear()

    def close(self):
        self._close_hooks();self.closed=True


def attach(machine,emit=None,*,set_status=None):
    """Ordinary CLI opts in; other constructors/diagnostics remain unchanged."""
    from .machine import OT756Machine
    if type(machine)is not OT756Machine:return None
    detach(machine)
    observer=BootProgress(machine,emit or(lambda message:print(message,flush=True)),set_status)
    try:observer.install()
    except Exception:return None
    _REPORTERS[machine]=observer
    return observer


def reporter(machine):
    observer=_get(machine)
    return observer if observer is not None and not observer.closed else None


def detach(machine):
    observer=_get(machine)
    if observer is not None:
        observer.close()
        try:del _REPORTERS[machine]
        except (KeyError,TypeError):pass


def rebind(previous,replacement):
    observer=_get(previous)
    if observer is not None:
        detach(previous)
        attach(replacement, observer.emit, set_status=observer.set_status)
