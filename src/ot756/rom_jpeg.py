"""Bounded baseline JPEG ROM compatibility with original native ownership.

Real guest memory-manager, file-source and cleanup callbacks run with normal
IRQs and clocks. RGB decoding uses a bounded host decoder; native sources,
heap/row leases and rendering remain unchanged. There is no host file access
or direct LCD write.
"""
from collections import deque
import struct

from unicorn.arm_const import UC_ARM_REG_CPSR
from phoneemu.errors import Trap
from . import camera, jpeg_abi as abi
from . import jpeg_codec

POLICY = abi.POLICY
ZERO_ROWS = {width*3: bytes(width*3) for width, height in camera.DIMENSIONS.values()}
ZERO_ROWS.update({((width+d-1)//d)*3: bytes(((width+d-1)//d)*3)
                  for width, height in camera.DIMENSIONS.values() for d in (2, 4, 8)})


class JpegLibrary:
    def __init__(self, machine):
        self.machine = machine
        self.calls = self.bytes_read = 0
        self.sessions = {}
        self.active = None
        self.history = deque(maxlen=32)

    def _fail(self, reason):
        raise Trap(f'OT756 baseline JPEG HLE guard: {reason}; {self.machine.context()}')

    def recognizes(self, address):
        return address in abi.APIS or (self.active is not None and address == self.active['gate'])

    def _ram(self, address, size, purpose):
        if type(address) is not int or type(size) is not int or size < 1:
            self._fail('invalid '+purpose+' extent')
        lib = self.machine.rom_library
        lib._ram(address, size, 'JPEG '+purpose)
        lib._mapped(address, size, 'r', 'JPEG '+purpose)
        from .machine import COPY_RANGES
        from .copied_data import COPY_RANGE
        if any(address < a+n and a < address+size for a, raw, n in COPY_RANGES
               if (a, raw, n) != COPY_RANGE):
            self._fail(purpose+' overlaps copied instructions')

    def _code(self, pointer):
        size = 2 if pointer & 1 else 4
        if not pointer or (pointer & ~1) % size:
            self._fail('invalid native callback/return alignment')
        self.machine.rom_library._mapped(pointer & ~1, size, 'x', 'JPEG callback/return')
        self.machine.rom_library._original(pointer & ~1, size)

    def _span(self, span):
        address, raw, size = span
        if self.machine.read(address, size) != self.machine.firmware.data[raw:raw+size]:
            self._fail('original import/native callback code changed')

    def _heap(self, pointer, required):
        """Prove the real native allocator's live payload and used-list lease."""
        m = self.machine
        self._ram(pointer-0x14, required+0x14, 'native allocation')
        raw = m.read(pointer-0x14, 0x14)
        tail = int.from_bytes(raw[2:4], 'little')
        if pointer & 3 or raw[:2] != b'\xbc\x3c' or tail > 0xFFF:
            self._fail('native allocation live tag/capacity')
        page = (pointer-0x14) & ~0xFFF
        self._ram(page, 0x10, 'allocation page')
        if m.read(page, 2) != b'\xaa\x3b':
            self._fail('native allocation page tag')
        cls = m.u32(page+12)
        self._ram(cls, 0x28, 'allocation class')
        capacity, kind = m.u32(cls+0x20), m.read(cls+0x26, 1)[0]
        size = tail
        if capacity >= 0x1000:
            # The original allocator stores only request&FFF in the header.
            # Its native free/realloc reconstruct the extent from page+2.
            pages = m.read(page+2, 1)[0]
            overhead = 1 if tail+36 <= 4096 else 2
            if pages < overhead or pointer != page+36:
                self._fail('native multi-page allocation geometry')
            size = ((pages-overhead) << 12)+tail
            capacity = (pages << 12)-36
        if not required <= size <= min(capacity, 65532):
            self._fail('native allocation class capacity')
        self._ram(pointer, size, 'native allocation payload')
        trailer = (capacity >= size+2 if kind != 1 else (tail+36) & 0xFFF not in (0, 0xFFF))
        if trailer:
            end = pointer+size+(size & 1)
            self._ram(end, 2, 'allocation trailer')
            if m.read(end, 2) != b'\xbc\x3c':
                self._fail('native allocation trailer')
        following, previous = struct.unpack_from('<II', raw, 4)
        self._ram(previous, 8, 'allocation predecessor')
        if m.u32(previous+4) != pointer-0x14:
            self._fail('native allocation predecessor backlink')
        if following:
            self._ram(following, 12, 'allocation successor')
            if m.u32(following+8) != pointer-0x14:
                self._fail('native allocation successor backlink')
        return size

    def _pool(self, s, pointer, size, pool, *, large=False):
        """A native JPEG suballocation must lie in its used pool extent."""
        self._ram(pointer, size, 'native JPEG pool output')
        m = self.machine
        head, seen = m.u32(s['memory']+(60 if large else 52)+pool*4), set()
        while head:
            if head in seen or len(seen) >= 64:
                self._fail('native JPEG pool list cycle/extent')
            seen.add(head)
            allocated = self._heap(head, 12)
            used, free = m.u32(head+4), m.u32(head+8)
            if used+free+12 > allocated:
                self._fail('native JPEG pool allocation extent')
            if head+12 <= pointer < pointer+size <= head+12+used:
                return
            head = m.u32(head)
        self._fail('output lacks its native JPEG pool lease')

    def _frame_exclusion(self, address, size):
        frame = self.active['frame'] if self.active is not None else self.machine.cpu.reg(13)-16
        if address < frame+16 and frame < address+size:
            self._fail('JPEG storage overlaps borrowed continuation frame')

    def _session(self, pointer):
        s = self.sessions.get(pointer)
        if type(s) is not dict or set(s) != abi.SESSION_FIELDS or s['pointer'] != pointer:
            self._fail('unknown/closed native JPEG object')
        m = self.machine
        self._heap(pointer, abi.STRUCT_SIZE)
        self._ram(s['error'], 132, 'native error manager')
        self._heap(s['memory'], abi.MEMORY_SIZE)
        if (m.u32(pointer) != s['error'] or m.u32(pointer+4) != s['memory']
                or m.read(s['memory'], 44) != struct.pack('<11I', *abi.MEMORY_CALLBACKS)
                or m.read(pointer+16, 1) != b'\x01'):
            self._fail('native JPEG error/memory/object ownership')
        expected_state = {'created': 200, 'header': 202, 'scanning': 205, 'finished': 200}.get(s['phase'])
        if expected_state is None or m.u32(pointer+20) != expected_state:
            self._fail('native JPEG phase/global-state ownership')
        if s['source'] is not None:
            if m.u32(pointer+24) != s['source']:
                self._fail('native JPEG source ownership changed')
            self._pool(s, s['source'], abi.SOURCE_SIZE, 0)
        if s['phase'] != 'created':
            width, height, components = self._image_header(s)
            if m.read(pointer+28, 12) != struct.pack('<3I', width, height, components):
                self._fail('native JPEG header changed')
            if s['phase'] in ('scanning', 'finished'):
                width, height = self._dimensions(s)
                if (m.read(pointer+108, 16) != struct.pack('<4I', width, height, 3, 3)
                        or m.u32(pointer+136) != s['row']
                        or m.u32(pointer+44) != 1 or m.u32(pointer+48) != s['denominator']
                        or m.read(pointer+41, 1) != b'\x02'):
                    self._fail('native JPEG output progress changed')
        return s

    def _word(self, address, value):
        self._ram(address, 4, 'scalar output')
        if address & 3:
            self._fail('unaligned scalar output')
        self.machine.memory.write_code(address, struct.pack('<I', value))

    def prepare(self, address, width):
        m, cpu = self.machine, self.machine.cpu
        if not self.recognizes(address) or not m.profile.rom_library_hle:
            return None
        if (type(self) is not JpegLibrary or m.jpeg_library is not self
                or m.pending is not None or m.device_transaction is not None):
            self._fail('foreign owner or unfinished bus work')
        m.rom_library._image()
        self._span(abi.IMPORT_CODE_SPAN)
        returning = self.active is not None and address == self.active['gate']
        if returning:
            a = self.active
            regs, cpsr = a['origin']['registers'], a['origin']['cpsr']
            if (width != 2 or cpu.cpsr & 0x3F != (cpsr & 0x1F) | 0x20
                    or cpu.cpsr & 0xC0 != cpsr & 0xC0 or cpu.reg(13) != a['frame']
                    or [cpu.reg(i) for i in range(4, 12)] != regs[4:12]):
                self._fail('native continuation stack/mode/register ownership')
        else:
            if self.active is not None:
                self._fail('concurrent/recursive JPEG continuation')
            target, operation = abi.APIS[address]
            if (width != 4 or cpu.cpsr & 0x20 or cpu.reg(15) != address
                    or cpu.reg(12) != target or m.remapped is not True):
                self._fail('original ARM import target/lifetime')
            self._code(cpu.reg(14))
            sp = cpu.reg(13)
            if sp & 7:
                self._fail('native continuation stack alignment')
            self._ram(sp-0x10, 0x10, 'continuation frame')
            pointer = cpu.reg(0)
            self._heap(pointer, abi.STRUCT_SIZE)
            self._frame_exclusion(pointer, abi.STRUCT_SIZE)
            if operation == 'create':
                if (cpu.reg(1) != 62 or cpu.reg(2) != abi.STRUCT_SIZE
                        or pointer in self.sessions or len(self.sessions) >= 4):
                    self._fail('decompressor version/size/lifetime')
                self._ram(m.u32(pointer), 132, 'native error manager')
                self._frame_exclusion(m.u32(pointer), 132)
                self._code(m.u32(m.u32(pointer)))
            else:
                s = self._session(pointer)
                self._frame_exclusion(s['error'], 132)
                self._frame_exclusion(s['memory'], abi.MEMORY_SIZE)
                if operation == 'header':
                    if s['phase'] != 'created' or cpu.reg(1) != 1:
                        self._fail('header phase/required image')
                    source = m.u32(pointer+24)
                    self._pool(s, source, abi.SOURCE_SIZE, 0)
                    self._frame_exclusion(source, abi.SOURCE_SIZE)
                    self._pool(s, m.u32(source+32), 1048, 0)
                    self._frame_exclusion(m.u32(source+32), 1048)
                    for off in (8, 12, 24):
                        self._code(m.u32(source+off))
                elif operation == 'start':
                    if (s['phase'] != 'header' or m.u32(pointer+44) != 1
                            or m.u32(pointer+48) not in (1, 2, 4, 8)
                            or m.read(pointer+41, 1) != b'\x02'):
                        self._fail('RGB start/scale/phase')
                elif operation == 'scanlines':
                    if s['phase'] != 'scanning' or not 1 <= cpu.reg(2) <= 160:
                        self._fail('scanline phase/count')
                    self._rows(s, cpu.reg(1), cpu.reg(2))
        return dict(cpu=cpu.snapshot(), address=address, returning=returning)

    def _dimensions(self, s):
        width, height = self._image_dimensions(s)
        d = s['denominator']
        return (width+d-1)//d, (height+d-1)//d

    def _image_dimensions(self, s):
        return self._image_header(s)[:2]

    def _image_header(self, s):
        resolution = s['resolution']
        if type(resolution) is int and resolution in camera.DIMENSIONS:
            return (*camera.DIMENSIONS[resolution], 3)
        # Preserve the eight-field session schema. A non-catalog resolution
        # owns immutable complete source bytes, never a host path or pixels.
        if type(resolution) is bytes:
            try:
                width, height, _ = jpeg_codec.decode(resolution)
                return width, height, jpeg_codec.geometry(resolution)[2]
            except ValueError as error:
                self._fail(str(error))
        self._fail('unknown saved JPEG dimensions/source')

    def _rows(self, s, rows, requested):
        width, height = self._dimensions(s)
        count = min(requested, height-s['row'])
        if self.machine.u32(s['pointer']+136) != s['row']:
            self._fail('native output scanline changed')
        if count:
            self._pool(s, rows, count*4, 1)
            self._frame_exclusion(rows, count*4)
            pointers = [self.machine.u32(rows+4*i) for i in range(count)]
            for p in pointers:
                self._pool(s, p, width*3, 1, large=True)
                self._frame_exclusion(p, width*3)
                if p < rows+count*4 and rows < p+width*3:
                    self._fail('scanline data overlaps row-pointer output')
            return pointers
        return []

    def apply(self, ticket):
        if (type(ticket) is not dict or set(ticket) != {'cpu', 'address', 'returning'}
                or self.machine.cpu.snapshot() != ticket['cpu']
                or self.prepare(ticket['address'], 2 if ticket['returning'] else 4) != ticket):
            self._fail('import changed before completion')
        m, cpu = self.machine, self.machine.cpu
        if ticket['returning']:
            a = self.active
            pointer = a['pointer']
            if a['stage'] == 'create_memory':
                memory = m.u32(pointer+4)
                s = dict(pointer=pointer, error=m.u32(pointer), memory=memory, source=None,
                         phase='created', resolution=None, denominator=1, row=0)
                self._heap(memory, abi.MEMORY_SIZE)
                self.sessions[pointer] = s
                m.memory.write_code(pointer+16, b'\x01')
                self._word(pointer+20, 200)
                self._session(pointer)
                return self._finish(0)
            s = self._session(pointer) if a['stage'] != 'destroy_memory' else self.sessions[pointer]
            if a['stage'] == 'source_init':
                a['input'], a['input_state'] = b'', (0, False, None, False)
                return self._guest(m.u32(s['source']+12), (pointer,), 'source_fill')
            if a['stage'] == 'source_fill':
                source = s['source']
                count, data = m.u32(source+4), m.u32(source)
                if cpu.reg(0) != 1 or not 0 < count <= 1048 or data != m.u32(source+32):
                    self._fail('native source did not provide a bounded JPEG chunk')
                self._pool(s, data, count, 0)
                previous = a['input']
                payload = previous+m.read(data, count)
                catalog = next((key for key, jpeg in camera.BLACK_JPEGS.items()
                                if payload == jpeg), None)
                if catalog is not None:
                    # The established halfword camera transport includes its
                    # exact one-byte padding after EOI. Preserve that receipt.
                    state, end = a['input_state'], len(payload)
                else:
                    try:
                        state, end = jpeg_codec.advance(payload, a['input_state'])
                    except ValueError as error:
                        self._fail(str(error))
                consumed = count if end is None else end-len(previous)
                self._word(source, data+consumed)
                self._word(source+4, count-consumed)
                if end is None:
                    if len(payload) >= jpeg_codec.MAX_INPUT_BYTES:
                        self._fail('JPEG source exhausted its bounded input extent')
                    a['input'], a['input_state'] = payload, state
                    return self._guest(m.u32(source+12), (pointer,), 'source_fill')
                payload = payload[:end]
                resolution = catalog
                if resolution is None:
                    try:
                        width, height, _ = jpeg_codec.decode(payload)
                        components = jpeg_codec.geometry(payload)[2]
                    except ValueError as error:
                        self._fail(str(error))
                    resolution = payload
                else:
                    width, height = camera.DIMENSIONS[resolution]
                    components = 3
                self.bytes_read += len(payload)
                s['resolution'], s['phase'] = resolution, 'header'
                for off, value in ((28, width), (32, height), (36, components), (44, 1), (48, 1), (20, 202)):
                    self._word(pointer+off, value)
                m.memory.write_code(pointer+40, bytes((1 if components == 1 else 3, 2)))
                return self._finish(1)
            if a['stage'] == 'abort_pool':
                # Generic image close also aborts header-only queries. This
                # void reset is not a successful decode/scanline completion.
                s.update(phase='created', resolution=None, source=None, denominator=1, row=0)
                self._word(pointer+20, 200)
                return self._finish(0)
            if a['stage'] == 'destroy_memory':
                del self.sessions[pointer]
                self._word(pointer+4, 0)
                self._word(pointer+20, 0)
                return self._finish(0)
            self._fail('unknown native continuation stage')
        operation = abi.APIS[ticket['address']][1]
        origin = ticket['cpu']
        regs = origin['registers']
        pointer, sp = regs[0], regs[13]
        self.active = dict(operation=operation, origin=origin, gate=ticket['address']-12,
                           frame=sp-0x10, old_frame=m.read(sp-0x10, 0x10),
                           stage='start', pointer=pointer)
        if operation == 'create':
            self._span(abi.MEMORY_INIT_SPAN)
            error, client = m.read(pointer, 4), m.read(pointer+12, 4)
            m.memory.write_code(pointer, bytes(abi.STRUCT_SIZE))
            m.memory.write_code(pointer, error)
            m.memory.write_code(pointer+12, client)
            return self._guest(abi.NATIVE_MEMORY_INIT, (pointer,), 'create_memory')
        s = self._session(pointer)
        if operation == 'header':
            s['source'] = m.u32(pointer+24)
            return self._guest(m.u32(s['source']+8), (pointer,), 'source_init')
        if operation == 'start':
            s['denominator'] = m.u32(pointer+48)
            s['phase'] = 'scanning'
            width, height = self._dimensions(s)
            for off, value in ((108, width), (112, height), (116, 3), (120, 3), (124, 1), (136, 0), (20, 205)):
                self._word(pointer+off, value)
            return self._finish(1)
        if operation == 'scanlines':
            rows = self._rows(s, regs[1], regs[2])
            width, height = self._dimensions(s)
            if type(s['resolution']) is bytes:
                try:
                    decoded_width, decoded_height, rgb = jpeg_codec.decode(s['resolution'], s['denominator'])
                except ValueError as error:
                    self._fail(str(error))
                if (decoded_width, decoded_height) != (width, height):
                    self._fail('decoded JPEG output geometry changed')
                for index, row in enumerate(rows, s['row']):
                    m.memory.write_code(row, rgb[index*width*3:(index+1)*width*3])
            else:
                for row in rows:
                    m.memory.write_code(row, ZERO_ROWS[width*3])
            s['row'] += len(rows)
            self._word(pointer+136, s['row'])
            return self._finish(len(rows))
        if operation == 'abort':
            return self._guest(m.u32(s['memory']+36), (pointer, 1), 'abort_pool')
        if operation == 'destroy':
            return self._guest(m.u32(s['memory']+40), (pointer,), 'destroy_memory')
        self._fail('unknown JPEG operation')

    def _guest(self, function, args, stage):
        self._code(function)
        a, cpu = self.active, self.machine.cpu
        a['stage'] = stage
        for i, value in enumerate(args):
            cpu.set_reg(i, value)
        cpu.set_reg(13, a['frame'])
        cpu.set_reg(14, a['gate'] | 1)
        cpu.branch(function)

    def _finish(self, result):
        a, m = self.active, self.machine
        regs = a['origin']['registers']
        m.memory.write_code(a['frame'], a['old_frame'])
        for i in range(1, 15):
            m.cpu.set_reg(i, regs[i])
        m.cpu.uc.reg_write(UC_ARM_REG_CPSR, a['origin']['cpsr'])
        m.cpu.return_call(result)
        self.calls += 1
        record = dict(operation=a['operation'], result=result, pointer=a['pointer'])
        self.history.append(record)
        self.active = None
        m.trace('rom_jpeg', 'library_return', policy=POLICY, **record)

    def validate_state(self):
        if (set(vars(self)) != {'machine', 'calls', 'bytes_read', 'sessions', 'active', 'history'}
                or type(self.calls) is not int or self.calls < 0
                or type(self.bytes_read) is not int or not 0 <= self.bytes_read <= self.calls*jpeg_codec.MAX_INPUT_BYTES
                or type(self.sessions) is not dict or len(self.sessions) > 4 or self.active is not None
                or type(self.history) is not deque or self.history.maxlen != 32
                or len(self.history) != min(self.calls, 32)):
            raise ValueError('Invalid OT756 JPEG library state or active native continuation')
        self.machine.rom_library._image()
        for pointer in self.sessions:
            s = self._session(pointer)
            if (any(type(s[k]) is not int or not 0 < s[k] < 1 << 32
                    for k in ('pointer', 'error', 'memory'))
                    or s['source'] is not None and (type(s['source']) is not int or not 0 < s['source'] < 1 << 32)
                    or s['phase'] not in ('created', 'header', 'scanning', 'finished')
                    or type(s['denominator']) is not int or s['denominator'] not in (1, 2, 4, 8)
                    or type(s['row']) is not int or s['row'] < 0):
                raise ValueError('Invalid OT756 JPEG typed session')
            if s['phase'] == 'created':
                if s['source'] is not None or s['resolution'] is not None or s['denominator'] != 1 or s['row']:
                    raise ValueError('Invalid OT756 JPEG created session')
            elif (s['source'] is None or s['row'] > self._dimensions(s)[1]
                  or s['phase'] == 'header' and (s['row'] or s['denominator'] != 1)
                  or s['phase'] == 'finished' and s['row'] != self._dimensions(s)[1]):
                raise ValueError('Invalid OT756 JPEG bounded session progress')
        for r in self.history:
            if (type(r) is not dict or set(r) != {'operation', 'result', 'pointer'}
                    or r['operation'] not in {op for _, op in abi.APIS.values()} | {'finish'}
                    or any(type(r[k]) is not int or not 0 <= r[k] < 1 << 32 for k in ('result', 'pointer'))):
                raise ValueError('Invalid OT756 JPEG return history')

    def summary(self):
        return dict(policy=POLICY, calls=self.calls, bytes_read=self.bytes_read,
                    sessions=len(self.sessions), active=None if self.active is None else self.active['stage'],
                    history=list(self.history), scope='bounded baseline JPEG RGB decoding; native source/heap/rendering')
