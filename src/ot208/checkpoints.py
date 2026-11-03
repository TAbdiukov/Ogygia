"""Read-only native OT-208 development checkpoints, never guest substitutes."""
from copy import deepcopy
from hashlib import sha256

from unicorn import UC_HOOK_CODE, UcError

from .variant import UNLOCKED_IMAGE_SHA256


NO_SIM_READY_PC = 0x0801C642
NO_SIM_SCREEN = 0x36E5
SETUP_START, SETUP_SIZE = 0x0801C53C, 0x108
SETUP_SHA256 = '23cda3b2b7bfccbb55e7522f1af2926e9325dfb5467ce40ab1ff13e270d0e805'


class NoSIMReadyCheckpoint:
    """Stop once the unchanged unlocked no-SIM entry finishes key setup.

    Registration only installs a host observer. The checkpoint publishes no
    contact, native callback, interrupt, peripheral reply, memory write or tick.
    A mismatch is diagnostic; it cannot turn a partial draw into a ready state.
    """
    def __init__(self, machine):
        if machine.profile.variant != 'alnl1-unlocked':
            raise ValueError('No-SIM ready checkpoint requires the explicit unlocked variant')
        if machine.firmware_sha256 != UNLOCKED_IMAGE_SHA256:
            raise ValueError('No-SIM ready checkpoint requires the verified unlocked image')
        self.machine = machine
        self._proof = None
        self._rejection = None
        self._closed = False
        self._hook = machine.uc.hook_add(UC_HOOK_CODE, self._arrive,
            begin=NO_SIM_READY_PC, end=NO_SIM_READY_PC)

    def _read(self, address, size):
        data = self.machine.diagnostic_memory_read(address, size)
        if not isinstance(data, (bytes, bytearray, memoryview)) or len(data) != size:
            raise ValueError(f'incomplete native checkpoint read {address:#010x}+{size:#x}')
        return bytes(data)

    def _u32(self, address):
        return int.from_bytes(self._read(address, 4), 'little')

    def _arrive(self, uc, address, width, user):
        if self._closed:
            return
        machine = self.machine
        if machine.pending is not None:
            # A later observer must never overwrite an earlier diagnostic.
            self._rejection = 'an earlier native stop is already pending'
            self.close()
            uc.emu_stop()
            return
        try:
            offset = SETUP_START - machine.profile.image_base
            expected_code = machine.firmware.data[offset:offset + SETUP_SIZE]
            screens = self._read(0x712C6, 4)
            screen_ids = [int.from_bytes(screens[:2], 'little'), int.from_bytes(screens[2:], 'little')]
            frame = machine.display.last_frame
            expected_edges = [dict(contact=6, pressed=True, sequence=1),
                              dict(contact=6, pressed=False, sequence=2)]
            guards = dict(
                exact_boundary=address == NO_SIM_READY_PC and width == 2 and machine.cpu.reg(15) == NO_SIM_READY_PC,
                live_native_setup=(len(expected_code) == SETUP_SIZE
                    and sha256(expected_code).hexdigest() == SETUP_SHA256
                    and self._read(SETUP_START, SETUP_SIZE) == expected_code),
                no_sim_screen=screen_ids == [NO_SIM_SCREEN, NO_SIM_SCREEN],
                entry_exit_handlers=(self._u32(0x712D0), self._u32(0x712D4)) == (0x0801C53D, 0x08021995),
                softkey_up_handlers=(self._u32(0xA0300), self._u32(0xA030C)) == (0x0801C259, 0x08051E65),
                native_keymap=self._u32(0x42DD8) == 0x0823C1E8 and self._read(0x0823C1EF, 1) == b'\x0A',
                native_star_conversion=self._read(0x0825361C, 8) == bytes.fromhex('0a0012000b000a02'),
                native_star_handler=self._u32(0x71450) == 0x08027EC1,
                no_prior_key_callback=type(machine.native_key_event_count) is int and machine.native_key_event_count == 0,
                only_boot_edges=(machine.boot_power_installed is True and machine.boot_power_contact == 6
                    and type(machine.keypad.edge_count) is int and machine.keypad.edge_count == 2
                    and list(machine.keypad.recent_edges) == expected_edges and not machine.keypad.pressed),
                empty_key_ring=self._read(0x42E38, 2) == b'\0\0',
                released_key_cache=self._read(0x42DF0, 6) == b'\xFF' * 6 and self._read(0x42DD2, 1) == b'\0',
                native_keypad_irq=machine.native_irq_line(8) == 7,
                native_keypad_registration=self._read(0x40005FA4 + 7 * 12, 12) == bytes.fromhex('07000000c5920e08a4302308'),
                keypad_irq_unmasked=not machine.interrupts.mask & (1 << 7),
                no_pending_contact_irq=machine._pending_contact_irq is False,
                native_frame=(frame is not None and frame.width == frame.height == 128
                    and len(frame.raw) == 128 * 128 * 2 and len(frame.rgb) == 128 * 128 * 3),
            )
            if not all(guards.values()):
                raise ValueError(', '.join(name for name, passed in guards.items() if not passed))
            proof = dict(classification='CONFIRMED native no-SIM key-setup checkpoint',
                firmware_sha256=machine.firmware_sha256, pc=address,
                instruction_admissions=machine.instruction_clock(), device_clock_ticks=machine.device_clock(),
                screen_ids=screen_ids, guards=guards,
                baseline_frame=frame.metadata['frame'], baseline_rgb_sha256=sha256(frame.rgb).hexdigest(),
                baseline_raw_sha256=sha256(frame.raw).hexdigest(),
                native_setup_sha256=sha256(expected_code).hexdigest(),
                keypad_edge_count=machine.keypad.edge_count, native_key_event_count=machine.native_key_event_count,
                guest_writes=False, supplied_input=False, forced_irq=False, advanced_ticks=False)
        except (ValueError, AttributeError, TypeError, KeyError, UcError) as error:
            self._rejection = str(error)
            self.close()
            machine.pending = ('trap', 'OT208 no-SIM ready checkpoint guard: ' + str(error))
            uc.emu_stop()
            return
        self._proof = proof
        self.close()
        machine.pending = ('stop', 'no_sim_ready')
        uc.emu_stop()
        machine.trace('boot', 'no_sim_ready_checkpoint', **deepcopy(proof))

    def snapshot(self):
        return dict(ready=self._proof is not None, proof=deepcopy(self._proof),
                    rejection=self._rejection, closed=self._closed)

    def close(self):
        if not self._closed:
            self.machine.uc.hook_del(self._hook)
            self._hook = None
            self._closed = True
