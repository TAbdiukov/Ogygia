"""Read-only ALNL1 native task boundaries; no scheduler or guest state changes.

The image names Nucleus PLUS ARM 7/9 1.11.19. These observations establish
executed creation/dispatch boundaries only, never task message or UI acceptance.
"""
from collections import deque
import hashlib

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256, UNLOCKED_VARIANT


CREATE_ENTRY = 0x081D3FD4
CREATE_EXIT = 0x081D4092  # r0 already holds the TCB, before POP {r4-r7,pc}
SCHEDULER_ENTRY = 0x40000494
DISPATCH_ENTRY = 0x4000051C
KEY_WORKER_ENTRY = 0x081D4700
CURRENT_TCB = 0x40006594
TCB_SIZE = 0xB0
# Live address, immutable source offset, size, fingerprint. SRAM is guest copied.
FINGERPRINTS = {
    'creation': (CREATE_ENTRY, 0x1D3FD4, 0xC0,
                 '2ecc9f752a5f3b831a6e99034b8b46421575b79b43ab06731f31277dc21c773b'),
    'scheduler': (SCHEDULER_ENTRY, 0x27CA24, 0xD8,
                  '0862b71ea72c6ebb5ce3842d1eb749d12c820c21f94364dcc8c62d916df16acf'),
    'key_worker': (KEY_WORKER_ENTRY, 0x1D4700, 0x28,
                   '60cc1e267c56061373b3641e3ecce995042c69fc07c8b34998fc32418422a243'),
}


class NativeTaskEvidence:
    """Hook only ``hook_pcs``; pass their actual executed address to observe.

    Ordinary pointers are bounded before reading. Pointer anomalies are evidence
    errors, not substituted task state. Code/image mismatches diagnose a wrong
    observer contract. This class has no guest-write or device-read operations.
    """
    hook_pcs = (CREATE_ENTRY, CREATE_EXIT, SCHEDULER_ENTRY, DISPATCH_ENTRY,
                KEY_WORKER_ENTRY)

    def __init__(self, machine):
        self.machine = machine
        if (machine.profile.variant != UNLOCKED_VARIANT
                or machine.profile.image_base != 0x08000000
                or hashlib.sha256(machine.firmware.data).hexdigest() != UNLOCKED_IMAGE_SHA256):
            raise Trap('Native task observer requires the exact unlocked image')
        for name, (_, offset, size, digest) in FINGERPRINTS.items():
            if hashlib.sha256(machine.firmware.data[offset:offset + size]).hexdigest() != digest:
                raise Trap(f'Native task immutable {name} fingerprint mismatch')
        self.pending = {}
        self.recent = deque(maxlen=64)
        self.counts = dict(creation_attempts=0, creation_returns=0,
                           confirmed_creations=0, scheduler_entries=0,
                           dispatch_entries=0, confirmed_dispatches=0,
                           key_worker_entries=0)

    def _memory_error(self, address, size, *, writable=False):
        if (type(address) is not int or type(size) is not int or address < 0
                or size <= 0 or address + size > 0x100000000):
            return 'invalid_or_wrapping_extent'
        permissions = 'rw' if writable else 'r'
        profile = self.machine.profile
        if writable and not (0 <= address < address + size <= profile.low_ram_size
                             or profile.ram_base <= address < address + size
                             <= profile.ram_base + profile.ram_size):
            return 'outside_configured_ram'
        if not any(all(p in region.permissions for p in permissions)
                   and region.base <= address
                   and address + size <= region.base + region.size
                   for region in self.machine.memory.descriptors):
            return 'outside_ordinary_memory'
        return None

    def _read(self, address, size, *, writable=False):
        error = self._memory_error(address, size, writable=writable)
        if error:
            return None, error
        return self.machine.read(address, size), None

    def _guard(self, name):
        address, _, size, digest = FINGERPRINTS[name]
        code, error = self._read(address, size)
        if error or hashlib.sha256(code).hexdigest() != digest:
            raise Trap(f'Native task live {name} fingerprint mismatch')

    def _name(self, address):
        # Read bytewise so a valid short string near a region end stays valid.
        result = bytearray()
        for index in range(32):
            value, error = self._read(address + index, 1)
            if error:
                return None, error
            if not value[0]:
                try:
                    return result.decode('ascii'), None
                except UnicodeDecodeError:
                    return None, 'non_ascii_task_name'
            result += value
        return None, 'unterminated_task_name'

    @staticmethod
    def _word(data, offset):
        return int.from_bytes(data[offset:offset + 4], 'little')

    def _tcb(self, pointer):
        if pointer & 3:
            return None, ['unaligned_tcb']
        data, error = self._read(pointer, TCB_SIZE, writable=True)
        if error:
            return None, [error]
        result = dict(address=pointer, magic=self._word(data, 0xC),
                      name=data[0x10:0x18].split(b'\0', 1)[0].decode('ascii', 'replace'),
                      priority=data[0x1A], saved_sp=self._word(data, 0x2C),
                      stack_base=self._word(data, 0x24), stack_size=self._word(data, 0x30),
                      entry=self._word(data, 0x5C), dispatch_count=self._word(data, 0x1C))
        errors = [] if result['magic'] == 0x5441534B else ['unrecognized_tcb_magic']
        error = self._memory_error(result['stack_base'], result['stack_size'], writable=True)
        if error:
            errors.append('stack:' + error)
        return result, errors

    def observe(self, address):
        if address not in self.hook_pcs:
            raise Trap('Native task observer called outside its exact boundaries')
        reg = self.machine.cpu.reg
        event = dict(pc=address, sp=reg(13), lr=reg(14), errors=[],
                     classification='CONFIRMED executed native boundary',
                     scope='task boundaries only; no message exchange or GUI/input claim')
        if address in (CREATE_ENTRY, CREATE_EXIT):
            self._guard('creation')
        elif address in (SCHEDULER_ENTRY, DISPATCH_ENTRY):
            self._guard('scheduler')
        else:
            self._guard('key_worker')
        if address == CREATE_ENTRY:
            self.counts['creation_attempts'] += 1
            event.update(kind='task_creation_attempt', arguments=[reg(i) for i in range(4)],
                         name_pointer=reg(0), priority=reg(1), requested_stack_size=reg(2),
                         entry=reg(3))
            event['name'], error = self._name(reg(0))
            if error:
                event['errors'].append('name:' + error)
            if len(self.pending) < 64 or event['sp'] in self.pending:
                self.pending[event['sp']] = dict(event)
            else:
                event['errors'].append('pending_creation_bound_exceeded')
        elif address == CREATE_EXIT:
            self.counts['creation_returns'] += 1
            event.update(kind='task_creation_return', tcb_pointer=reg(0))
            attempt = self.pending.pop(event['sp'] + 20, None)
            saved, error = self._read(event['sp'], 20)
            if attempt is None:
                event['errors'].append('unmatched_creation_entry')
            elif error or self._word(saved, 16) != attempt['lr']:
                event['errors'].append('creation_return_frame_mismatch')
            event['tcb'], errors = self._tcb(reg(0))
            event['errors'] += errors
            if attempt is not None:
                event['attempt'] = {key: attempt[key] for key in
                                    ('name', 'entry', 'priority', 'requested_stack_size', 'sp', 'lr')}
                if attempt['errors']:
                    event['errors'].append('creation_entry_incomplete')
                tcb = event['tcb']
                if tcb and (tcb['entry'] != attempt['entry']
                            or tcb['priority'] != attempt['priority']
                            or not isinstance(attempt['name'], str)
                            or tcb['name'] != attempt['name'][:8]):
                    event['errors'].append('creation_tcb_disagrees_with_arguments')
            if not event['errors']:
                self.counts['confirmed_creations'] += 1
        elif address == SCHEDULER_ENTRY:
            self.counts['scheduler_entries'] += 1
            event['kind'] = 'native_scheduler_entry'
        elif address == DISPATCH_ENTRY:
            self.counts['dispatch_entries'] += 1
            event.update(kind='native_task_dispatch', tcb_pointer=reg(0))
            event['tcb'], errors = self._tcb(reg(0))
            event['errors'] += errors
            current, error = self._read(CURRENT_TCB, 4, writable=True)
            if error:
                event['errors'].append('current_tcb:' + error)
            else:
                event['current_tcb'] = self._word(current, 0)
                if event['current_tcb'] != reg(0):
                    event['errors'].append('dispatch_current_tcb_mismatch')
            tcb = event['tcb']
            if tcb and not errors:
                saved_sp = tcb['saved_sp']
                flags = None
                if saved_sp & 3:
                    header, error = None, 'unaligned_saved_sp'
                elif not (tcb['stack_base'] <= saved_sp
                          and saved_sp + 8 <= tcb['stack_base'] + tcb['stack_size']):
                    header, error = None, 'outside_task_stack'
                else:
                    spill = getattr(self.machine, 'fm_irq_spill', None)
                    if spill is not None:
                        flags = spill.diagnostic_saved_flags(saved_sp+4)
                    header, error = self._read(saved_sp, 4 if flags is not None else 8, writable=True)
                if error == 'outside_task_stack':
                    event['errors'].append('saved_frame_outside_task_stack')
                elif error:
                    event['errors'].append('saved_frame:' + error)
                else:
                    kind = self._word(header, 0)
                    size = 0x48 if kind == 1 else 0x30
                    if kind not in (0, 1):
                        event['errors'].append('unknown_saved_frame_kind')
                    elif not (tcb['stack_base'] <= saved_sp
                              and saved_sp + size <= tcb['stack_base'] + tcb['stack_size']):
                        event['errors'].append('saved_frame_outside_task_stack')
                    else:
                        # General registers are outside dispatch evidence. A
                        # saved CPSR can carry explicitly unknown flag lanes.
                        error = self._memory_error(saved_sp, size, writable=True)
                        resume, read_error = (self._read(saved_sp + size - 4, 4, writable=True)
                                              if error is None else (None, error))
                        error = error or read_error
                        if error:
                            event['errors'].append('saved_frame:' + error)
                        else:
                            event.update(frame_kind=kind, resume_pc=self._word(resume, 0))
                            if flags is None:
                                event['saved_cpsr'] = self._word(header, 4)
                            else:
                                event['saved_cpsr'], event['saved_cpsr_known_mask'] = flags
                if not event['errors']:
                    self.counts['confirmed_dispatches'] += 1
        else:
            self.counts['key_worker_entries'] += 1
            event['kind'] = 'native_drvkbd_worker_entry'
        self.recent.append(event)
        return event

    def snapshot(self):
        return dict(counts=dict(self.counts), pending_creation_count=len(self.pending),
                    recent=list(self.recent), policy='read-only exact-image native task observation',
                    message_exchange='NOT ESTABLISHED', gui_key_transition='NOT ESTABLISHED')
