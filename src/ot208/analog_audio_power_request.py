"""Capture one queued MCU analog-audio power request; no analog execution.

Primary low-five control fields are R/W, but full-word physical readback and
reserved lanes are not established. No stabilization, samples or IRQ is given.
"""
from copy import deepcopy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


PORT = 0x80500208
STORE_PC = 0x080D8EAA
RETURN_PC = 0x080D9784
FRAME_SP = 0x40005C14
CODE_WINDOWS = ((0x080D8E20, 0x104), (0x080D9650, 0x164), (0x08184AF8, 0x10C))
MED_TCB, KERNEL_CLOCK = 0x280AC, 0x40005ED8
MMI_BASE_TIMER = 0x2F548


def queued_med_sleep_is_current(read, read_word, image, sleep_clock, *, elapsed,
                                original_successor=0x2F8A4):
    """Check the active Sleep2 and its observed timer-list neighbors."""
    node = MED_TCB + 0x78
    if not (type(sleep_clock) is int and read_word(KERNEL_CLOCK) == (sleep_clock + elapsed) & 0xFFFFFFFF
            and read_word(0x40006594) == 0x29798 and read(MED_TCB + 0x18, 1) == b'\x02'
            and read_word(node - 4) == 1 and read_word(node + 8) == MED_TCB):
        return False
    successor = read_word(node + 0xC)
    delta = read_word(node + 4)
    if delta == 2:
        if successor == original_successor:
            return True  # Original capture.
        # A different live application timer can follow the same MED head.
        linked = med_sleep_head_links_match(read, read_word, successor)
    elif (delta == elapsed == 1 and original_successor == successor == 0x2F5DC
            and read_word(0x40005EC8) == node):
        # The preceding application timer expired, leaving MED one tick to go.
        linked = med_sleep_head_links_match(read, read_word, successor, delay=1)
    elif delta in (0, 1) and original_successor == successor == 0x2F5DC:
        # MED inherits the elapsed portion of its wait from the MMI_Base head.
        linked = _med_sleep_behind_mmi_base(read, read_word, node, successor, head_delay=2 - delta)
    else:
        return False
    code, size = 0x08101CEC, 0xB0
    offset = code - 0x08000000
    return linked and read(code, size) == image[offset:offset + size]


def _med_sleep_behind_mmi_base(read, read_word, node, successor, *, head_delay):
    head = MMI_BASE_TIMER
    owner = head - 0x30
    tail = read_word(head + 0x10)
    return (read_word(0x40005EC8) == head and read_word(KERNEL_CLOCK + 4) == head_delay
            and 0 < tail <= 0x100000 - 20 and not tail & 3 and tail not in (head, node, successor)
            and read_word(tail + 0x0C) == head
            and read(head, 16) == struct.pack('<4I', 1, head_delay, owner, node)
            and read(owner + 0x0C, 12) == b'EMITMMI_Base'
            and read_word(owner + 0x20) == 1
            and read_word(node) == 0 and read_word(node + 0x10) == head
            and read_word(successor) == 1 and read_word(successor + 8) == successor - 0x30
            and read_word(successor + 0x10) == node
            and read(successor - 0x24, 4) == b'EMIT' and read_word(successor - 0x10) == 1)


def med_sleep_head_links_match(read, read_word, successor, *, delay=2):
    """Verify MED heads the list and its successor is a live application timer."""
    node = MED_TCB + 0x78
    # Nucleus embeds the kind-1 timer at TIME+0x30 and stores its owner
    # at node+8. The application name and placement are unrelated to Sleep2.
    if not (0x30 < successor <= 0x100000 - 20 and not successor & 3):
        return False
    owner = successor - 0x30
    previous = read_word(node + 0x10)
    return (read_word(0x40005EC8) == node and read_word(KERNEL_CLOCK + 4) == delay
            and read_word(node + 0xC) == successor
            and 0 < previous <= 0x100000 - 20 and not (previous & 3)
            and previous not in (node, successor) and read_word(previous + 0xC) == node
            and read_word(node) == 0 and read_word(node + 4) == delay and read_word(successor) == 1
            and read_word(successor + 8) == owner
            and read_word(successor + 0x10) == node
            and read(owner + 0xC, 4) == b'EMIT' and read_word(owner + 0x20) == 1)


def med_sleep_successor_inserted(read, read_word, successor, previous_successor):
    """Check one live application timer inserted directly after waiting MED."""
    if not (type(previous_successor) is int and 0x30 < previous_successor <= 0x100000 - 20
            and not previous_successor & 3
            and previous_successor not in (MED_TCB + 0x78, successor)):
        return False
    previous_owner = previous_successor - 0x30
    following = read_word(previous_successor + 0x0C)
    return (0 < following <= 0x100000 - 20 and not following & 3
            and following not in (previous_successor, successor)
            and read_word(following + 0x10) == previous_successor
            and med_sleep_head_links_match(read, read_word, successor, delay=1)
            and read_word(successor + 4) == 0
            and read_word(successor + 0x0C) == previous_successor
            and read_word(previous_successor) == 1
            and read_word(previous_successor + 8) == previous_owner
            and read_word(previous_successor + 0x10) == successor
            and read(previous_owner + 0x0C, 4) == b'EMIT'
            and read_word(previous_owner + 0x20) == 1)


def keytone_wait_timer_pair_matches(zero_proof, ff_proof):
    """Join the observed FF timer link to the same zero/first-wait receipt."""
    zero_link = zero_proof.get('native_timer_entry')
    ff_link = ff_proof.get('native_timer_entry')
    if 'native_timer_inserted_before' not in ff_proof:
        return zero_link == ff_link
    inserted_before = ff_proof['native_timer_inserted_before']
    return (type(inserted_before) is int and inserted_before == zero_link and ff_link != zero_link
            and all(type(link) is int and 0x30 < link <= 0x100000 - 20
                    and not link & 3 and link != MED_TCB + 0x78 for link in (zero_link, ff_link))
            and type(zero_proof.get('kernel_clock')) is int
            and ff_proof.get('kernel_clock') == (zero_proof['kernel_clock'] + 1) & 0xFFFFFFFF)


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 pending analog audio power request: ' + detail)


class AnalogAudioPowerRequest:
    def __init__(self, firmware_data, backing_dict, *, memory_read, registers,
                 afe_start_snapshot, vbi_snapshot, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Analog audio power-request capture enable must be boolean')
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Analog audio power request requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or hashlib.sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Analog audio power-request unlocked image identity mismatch')
        if not isinstance(backing_dict, dict) or not all(callable(callback) for callback in
                (memory_read, registers, afe_start_snapshot, vbi_snapshot)):
            raise ValueError('Analog audio power request requires shared AFE and native provenance callbacks')
        self.enabled, self.backing = enabled, backing_dict
        self._read, self._regs, self._afe, self._vbi = memory_read, registers, afe_start_snapshot, vbi_snapshot
        self._request = None
        self._shutdown_cycle_low2 = None
        self._keytone_cycle_outputs = None
        self._shutdown_zero = None
        self._shutdown_audio_ff = None
        self._game_midi_power = None
        self._game_exit_zero = None
        self._post_f1_keytone_ff = None
        self._shutdown_audio_low2 = None
        self._shutdown_audio_final_zero = None
        self._second_shutdown_low2 = None
        self._second_keytone_zero = None
        self._second_keytone_ff = None
        self._voice_dac_route = None
        self._voice_dac_shutdown = None

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in (
                (0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'guard source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size,
               'ordinary-memory provenance is incomplete')
        return bytes(data)

    def _proof(self, sp):
        expected = {0: 0xFF, 1: PORT, 3: FRAME_SP, 4: 0x45B24, 5: 0x45B64, 6: 0,
                    13: FRAME_SP, 14: RETURN_PC | 1, 15: STORE_PC}
        _guard(type(sp) is int and sp == FRAME_SP and all(
            type(self._regs(register)) is int and self._regs(register) == value
            for register, value in expected.items()),
            'native queued-write operands, manager base or caller frame changed')
        _guard(self._ordinary(0x45B7C, 16) == struct.pack('<4I', 1, 1, PORT, 0xFF)
               and self._ordinary(FRAME_SP + 0x10, 8) == struct.pack('<2I', PORT, 0xFF),
               'the exact first queued address/value has not been consumed and copied to the native frame')
        _guard(self._ordinary(FRAME_SP + 0x18, 16) == struct.pack('<4I',
                    0x45BAC, 1, 0x580002A4, RETURN_PC | 1),
               'the native audio-manager caller saved frame changed')
        _guard(self._ordinary(0x45BAC, 24) == struct.pack('<6I', 0x10, 0, 1, 1, 0x08184AF9, 0x20040)
               and self._ordinary(0x45B75, 1) == b'\0'
               and self._ordinary(0x45B77, 2) == b'\0\0',
               'consumed audio packet/state or following native operation-disable guards changed')
        for address, size in CODE_WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'live register-queue helper, audio manager or callback code changed')
        afe, vbi = self._afe(), self._vbi()
        for state, expected_state in ((afe, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
                mcu_configuration_reasserts=1, shared_operation_bus_word=1)),
                (vbi, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
                    mcu_notification_requests=1, pending_notification=True))):
            _guard(isinstance(state, dict) and all(type(state.get(key)) is type(value) and state[key] == value
                for key, value in expected_state.items()), 'the actual MCU AFE/VBI predecessor requests must remain pending')
        for key, expected_record in (
                ('captured_start', dict(address=0x80400020, width=2, value=1, pc=0x081845A2)),
                ('captured_configuration_read', dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4)),
                ('captured_configuration_reassert', dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0))):
            record = afe.get(key)
            _guard(isinstance(record, dict) and record == expected_record
                   and all(type(record.get(field)) is int for field in expected_record),
                   'AFE predecessor request/configuration provenance changed')
        record = vbi.get('captured_request')
        _guard(isinstance(record, dict) and all(type(record.get(key)) is int and record[key] == value
            for key, value in dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86).items())
            and isinstance(record.get('proof'), dict) and record['proof'].get('afe_start_pending') is True,
            'the actual pending VBI notification is not tied to this AFE start request')
        _guard(all(type(self.backing.get(address)) is int and self.backing[address] == value
            for address, value in {0x80400000: 0, 0x80400020: 1, 0x80400024: 0x900,
                0x80500200: 0x77, 0x80500204: 0x1120, PORT: 0}.items()),
            'known native AFE/MIXED configuration changed before the first analog power request')

    def write_override(self, address, width, value, *, pc, sp=None):
        if self._request is not None:
            if address == PORT or pc == STORE_PC:
                _guard(False, 'future power stop/retry/reconfiguration remains unsupported while the request is pending')
            return False
        if not self.enabled:
            return False
        if pc != STORE_PC and (address != PORT or value == 0):
            return False  # Existing known-zero startup initialization keeps its owner.
        _guard(type(address) is int and address == PORT and type(width) is int and width == 2
               and type(value) is int and value == 0xFF and type(pc) is int and pc == STORE_PC,
               'only the exact first queued native halfword00FF request is captured')
        self._proof(sp)
        self._request = dict(address=address, width=width, value=value, pc=pc)
        self.backing[PORT] = value  # Authored control request; physical power state stays UNKNOWN.
        return True

    def read_override(self, address, width, *, pc=None, sp=None, r2=None):
        if address == PORT and self._request is not None:
            _guard(False, 'full-word reserved-lane readback and physical power state remain UNKNOWN after request00FF')
        return None

    def record_partial_low2_clear(self, *, value=0x1C, pc=0x081842BC):
        """Record the bounded same-word echo; reserved upper11 stay unknown."""
        expected = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        _guard(type(value) is int and value == 0x1C and type(pc) is int and pc == 0x081842BC
               and self._request == expected and all(type(self._request.get(key)) is int for key in expected)
               and getattr(self, '_partial_low2_clear', None) is None
               and getattr(self, '_pending_ff_restart', None) is None
               and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0xFF,
               'same-word low2 clear lacks the unchanged first FF request')
        record = dict(address=PORT, width=2, value=value, pc=pc,
                      source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        self.backing[PORT] = value  # Opaque representative, never complete physical readback.
        self._partial_low2_clear = record

    def record_second_queued_zero(self, *, value=0, pc=STORE_PC):
        """Retain one later MCU zero request; reserved readback stays unknown."""
        expected = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        partial = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
                       source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        _guard(type(value) is int and value == 0 and type(pc) is int and pc == STORE_PC
               and self._request == expected and all(type(self._request.get(k)) is int for k in expected)
               and getattr(self, '_partial_low2_clear', None) == partial
               and all(type(self._partial_low2_clear.get(k)) is int for k in partial)
               and getattr(self, '_second_queued_zero', None) is None
               and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0x1C,
               'second queued zero lacks the intact FF/partial1C output history')
        self.backing[PORT] = 0  # Current control representative; not physical full-word readback.
        self._second_queued_zero = dict(address=PORT, width=2, value=0, pc=STORE_PC)

    def record_third_queued_ff(self, *, value=0xFF, pc=STORE_PC):
        """Retain one third MCU FF bus output without claiming reserved readback."""
        expected = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        zero = dict(address=PORT, width=2, value=0, pc=STORE_PC)
        partial = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
                       source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        _guard(type(value) is int and value == 0xFF and type(pc) is int and pc == STORE_PC
               and self._request == expected and all(type(self._request.get(k)) is int for k in expected)
               and getattr(self, '_partial_low2_clear', None) == partial
               and all(type(self._partial_low2_clear.get(k)) is int for k in partial)
               and getattr(self, '_second_queued_zero', None) == zero
               and all(type(self._second_queued_zero.get(k)) is int for k in zero)
               and getattr(self, '_third_queued_ff', None) is None
               and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0,
               'third queued FF lacks the intact firstFF/partial1C/secondzero history')
        self.backing[PORT] = value  # Actual MCU bus request; physical reserved bits remain UNKNOWN.
        self._third_queued_ff = dict(address=PORT, width=2, value=value, pc=pc)

    def record_pending_ff_restart(self, *, value=0xFF, pc=STORE_PC):
        """Append the distinct secondFF ordering; never invent partial/zero history."""
        expected = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        _guard(type(value) is int and value == 0xFF and type(pc) is int and pc == STORE_PC
               and self._request == expected and all(type(self._request.get(k)) is int for k in expected)
               and all(getattr(self, name, None) is None for name in
                   ('_partial_low2_clear', '_second_queued_zero', '_third_queued_ff', '_pending_ff_restart'))
               and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0xFF,
               'pendingFF restart lacks the unchanged firstFF or contains another analog ordering')
        self.backing[PORT] = value  # Actual authored bus word; upper11 readback remains unknown.
        self._pending_ff_restart = dict(address=PORT, width=2, value=value, pc=pc)

    def record_second_shutdown_low2_clear(self, *, value=0x1C, pc=0x081842BC):
        """Append second same-word output; retain either actual earlier ordering."""
        expected = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        partial = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
                       source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        def exact(actual, wanted):
            return (type(actual) is dict and set(actual) == set(wanted)
                    and all(type(actual[k]) is type(v) and actual[k] == v for k, v in wanted.items()))
        # These receipts are created by native stores. Before then they can
        # be absent on a fresh machine or None on a restored machine.
        restart = getattr(self, '_pending_ff_restart', None)
        first_clear = getattr(self, '_partial_low2_clear', None)
        queued_zero = getattr(self, '_second_queued_zero', None)
        queued_ff = getattr(self, '_third_queued_ff', None)
        pending_restart = (exact(restart, expected)
            and first_clear is None and queued_zero is None and queued_ff is None)
        initial_cleanup = (restart is None
            and exact(first_clear, partial)
            and exact(queued_zero, dict(expected, value=0))
            and exact(queued_ff, expected))
        _guard(type(value) is int and value == 0x1C and type(pc) is int and pc == 0x081842BC
               and exact(self._request, expected) and (pending_restart or initial_cleanup)
               and self._second_shutdown_low2 is None
               and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0xFF,
               'second shutdown low2 lacks intact native earlier ordering or was already published')
        self._second_shutdown_low2 = dict(address=PORT, width=2, value=value, pc=pc,
            source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        self.backing[PORT] = value  # Same-word representative only; upper11 remain unknown.

    def record_second_keytone_queued_zero(self, *, value=0, pc=STORE_PC):
        """Append one actual queued zero after either retained second1C order."""
        first = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        partial = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
                       source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        def exact(record, expected):
            return (type(record) is dict and set(record) == set(expected)
                and all(type(record[k]) is type(v) and record[k] == v for k, v in expected.items()))
        pending_restart = (getattr(self, '_pending_ff_restart', None) == first
            and all(type(self._pending_ff_restart.get(k)) is int for k in first)
            and all(getattr(self, name, None) is None for name in
                ('_partial_low2_clear', '_second_queued_zero', '_third_queued_ff')))
        initial_cleanup = (getattr(self, '_pending_ff_restart', None) is None
            and exact(self._partial_low2_clear, partial)
            and exact(self._second_queued_zero, dict(first, value=0))
            and exact(self._third_queued_ff, first)
            and getattr(self, '_second_keytone_ff', None) is None)
        _guard(type(value) is int and value == 0 and type(pc) is int and pc == STORE_PC
               and self.enabled is True
               and self._request == first and all(type(self._request.get(k)) is int for k in first)
               and (pending_restart or initial_cleanup)
               and self._second_shutdown_low2 == partial
               and all(type(self._second_shutdown_low2.get(k)) is int for k in partial)
               and getattr(self, '_second_keytone_zero', None) is None
               and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0x1C,
               'second-keytone zero lacks an intact second1C ordering or was already published')
        self.backing[PORT] = 0  # MCU request only; upper11 physical readback remains unknown.
        self._second_keytone_zero = dict(address=PORT, width=2, value=0, pc=STORE_PC)

    def record_second_keytone_queued_ff(self, *, value=0xFF, pc=STORE_PC):
        """Append the next native FF after the recorded second-keytone zero."""
        first = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        partial = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
                       source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        zero = dict(address=PORT, width=2, value=0, pc=STORE_PC)
        def exact(record, expected):
            return (type(record) is dict and set(record) == set(expected)
                and all(type(record[k]) is type(v) and record[k] == v for k, v in expected.items()))
        pending_restart = (getattr(self, '_pending_ff_restart', None) == first
            and all(type(self._pending_ff_restart.get(k)) is int for k in first)
            and all(getattr(self, name, None) is None for name in
                ('_partial_low2_clear', '_second_queued_zero', '_third_queued_ff')))
        initial_cleanup = (getattr(self, '_pending_ff_restart', None) is None
            and exact(self._partial_low2_clear, partial)
            and exact(self._second_queued_zero, zero)
            and exact(self._third_queued_ff, first))
        _guard(type(value) is int and value == 0xFF and type(pc) is int and pc == STORE_PC
               and self.enabled is True
               and self._request == first and all(type(self._request.get(k)) is int for k in first)
               and (pending_restart or initial_cleanup)
               and self._second_shutdown_low2 == partial
               and all(type(self._second_shutdown_low2.get(k)) is int for k in partial)
               and getattr(self, '_second_keytone_zero', None) == zero
               and all(type(self._second_keytone_zero.get(k)) is int for k in zero)
               and getattr(self, '_second_keytone_ff', None) is None
               and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0,
               'second-keytone FF lacks intact FF/FF/second1C/zero history or was already published')
        self.backing[PORT] = value  # MCU bus word only; upper11 physical readback remains unknown.
        self._second_keytone_ff = dict(address=PORT, width=2, value=value, pc=STORE_PC)

    def record_shutdown_cycle_low2(self, *, cycle_serial=3, value=0x1C, pc=0x081842BC):
        """Append the evidenced next shutdown echo; preserve all older records."""
        first = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        zero = dict(address=PORT, width=2, value=0, pc=STORE_PC)
        partial = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
                       source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        if type(cycle_serial) is int and cycle_serial >= 4:
            ledger, outputs = self._shutdown_cycle_low2, self._keytone_cycle_outputs
            def exact(record, expected):
                return (isinstance(record, dict) and set(record) == set(expected)
                    and all(type(record.get(k)) is type(v) and record[k] == v for k, v in expected.items()))
            pending_restart = (exact(getattr(self, '_pending_ff_restart', None), first)
                and all(getattr(self, name, None) is None for name in
                    ('_partial_low2_clear', '_second_queued_zero', '_third_queued_ff')))
            initial_cleanup = (getattr(self, '_pending_ff_restart', None) is None
                and exact(self._partial_low2_clear, partial)
                and exact(self._second_queued_zero, zero) and exact(self._third_queued_ff, first))
            from .game_midi_request import keytone_serials
            serials = keytone_serials(self.snapshot(), cycle_serial)
            _guard(self.enabled is True and type(value) is int and value == 0x1C
                and type(pc) is int and pc == 0x081842BC
                and type(ledger) is tuple and len(ledger) == cycle_serial-3
                and all(exact(row, dict(cycle_serial=n+3, **partial)) for n, row in enumerate(ledger))
                and type(outputs) is tuple and len(outputs) == 2*len(serials)
                and exact(self._request, first) and (pending_restart or initial_cleanup)
                and exact(self._second_shutdown_low2, partial)
                and exact(getattr(self, '_second_keytone_zero', None), zero)
                and exact(getattr(self, '_second_keytone_ff', None), first)
                and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0xFF,
                'fresh shutdown clear lacks the complete separate prior shutdown/output ledger')
            for n, serial in enumerate(serials):
                pair = outputs[2*n:2*n+2]
                _guard(all(isinstance(row, dict) and set(row) == {'address','width','value','pc','proof'}
                    and all(type(row.get(k)) is int and row[k] == v for k, v in
                        dict(address=PORT,width=2,value=expected,pc=STORE_PC).items())
                    and isinstance(row.get('proof'), dict) and type(row['proof'].get('cycle_serial')) is int
                    and row['proof']['cycle_serial'] == serial
                    and type(row['proof'].get('keytone_request_write_ordinal')) is int
                    and row['proof']['keytone_request_write_ordinal'] > 0
                    and all(type(row['proof'].get(k)) is str and len(row['proof'][k]) == 64
                        and all(c in '0123456789abcdef' for c in row['proof'][k]) for k in
                        ('keytone_request_sha256','keytone_sleep_call_sha256'))
                    for row, expected in zip(pair,(0,0xFF)))
                    and pair[1]['proof'].get('zero_request_sha256') == hashlib.sha256(json.dumps(
                        pair[0],sort_keys=True,separators=(',',':')).encode()).hexdigest()
                    and all(type(pair[0]['proof'].get(k)) is type(pair[1]['proof'].get(k))
                        and pair[0]['proof'].get(k) == pair[1]['proof'].get(k) for k in
                        ('keytone_request_sha256','keytone_sleep_call_sha256','keytone_request_write_ordinal')),
                    'earlier queued zero/FF provenance changed before the next same-word echo')
            self._shutdown_cycle_low2 = (*ledger,dict(cycle_serial=cycle_serial, **partial))
            self.backing[PORT] = value  # Retain unknown upper11; this is not physical readback.
            return
        def exact_initial(record, expected):
            return (type(record) is dict and set(record) == set(expected)
                and all(type(record[k]) is type(v) and record[k] == v for k, v in expected.items()))
        pending_restart = (getattr(self, '_pending_ff_restart', None) == first
            and all(type(self._pending_ff_restart.get(k)) is int for k in first)
            and all(getattr(self, name, None) is None for name in
                ('_partial_low2_clear', '_second_queued_zero', '_third_queued_ff')))
        initial_cleanup = (getattr(self, '_pending_ff_restart', None) is None
            and exact_initial(self._partial_low2_clear, partial)
            and exact_initial(self._second_queued_zero, zero)
            and exact_initial(self._third_queued_ff, first))
        _guard(type(cycle_serial) is int and cycle_serial == 3
               and type(value) is int and value == 0x1C and type(pc) is int and pc == 0x081842BC
               and self.enabled is True and self._shutdown_cycle_low2 is None
               and self._request == first and (pending_restart or initial_cleanup)
               and self._second_shutdown_low2 == partial
               and getattr(self, '_second_keytone_zero', None) == zero
               and getattr(self, '_second_keytone_ff', None) == first
               and all(type(record.get(k)) is int for record, expected in
                   ((self._request, first),
                    (self._second_shutdown_low2, partial), (self._second_keytone_zero, zero),
                    (self._second_keytone_ff, first)) for k in expected)
               and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0xFF,
               'shutdown cycle3 clear requires unchanged FF/FF/second1C/zero/FF history and no replay')
        self._shutdown_cycle_low2 = (dict(cycle_serial=cycle_serial, **partial),)
        self.backing[PORT] = value  # Same-word representative; upper11 remain unknown.

    def record_keytone_cycle_output(self, *, cycle_serial=3, kind, request):
        """Append an actual fresh cycle's zero/FF without resetting old ledgers."""
        def digest(value):
            return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        def exact(record, expected):
            return (isinstance(record, dict) and set(record) == set(expected)
                and all(type(record.get(k)) is type(v) and record[k] == v for k, v in expected.items()))
        first = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC)
        zero = dict(first, value=0)
        partial = dict(address=PORT, width=2, value=0x1C, pc=0x081842BC,
                       source_known_value=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
        pending_restart=(exact(getattr(self,'_pending_ff_restart',None),first)
            and all(getattr(self,name,None) is None for name in
                ('_partial_low2_clear','_second_queued_zero','_third_queued_ff')))
        initial_cleanup=(getattr(self,'_pending_ff_restart',None) is None
            and exact(self._partial_low2_clear,partial) and exact(self._second_queued_zero,zero)
            and exact(self._third_queued_ff,first))
        _guard(self.enabled is True and type(cycle_serial) is int and cycle_serial >= 3
            and type(kind) is str and kind in ('zero', 'ff')
            and exact(self._request, first) and (pending_restart or initial_cleanup)
            and exact(self._second_shutdown_low2, partial)
            and exact(getattr(self, '_second_keytone_zero', None), zero)
            and exact(getattr(self, '_second_keytone_ff', None), first)
            and type(self._shutdown_cycle_low2) is tuple and len(self._shutdown_cycle_low2) == cycle_serial-2
            and all(exact(row,dict(cycle_serial=n+3,**partial))
                    for n,row in enumerate(self._shutdown_cycle_low2)),
            'keytone output requires the complete separate shutdown ledger and unchanged original history')
        value = 0 if kind == 'zero' else 0xFF
        _guard(isinstance(request, dict) and set(request) == {'address', 'width', 'value', 'pc', 'proof'}
            and all(type(request.get(k)) is int and request[k] == v for k, v in
                dict(address=PORT, width=2, value=value, pc=STORE_PC).items())
            and isinstance(request.get('proof'), dict), 'keytone cycle output is not the exact typed native H16 store')
        proof = request['proof']
        hashes = ('keytone_request_sha256', 'keytone_sleep_call_sha256', 'programming_history_sha256',
                  'shutdown_history_sha256', 'stop_history_sha256', 'source_analog_history_sha256',
                  'predecessor_history_sha256')
        scalar = ('cycle_serial', 'keytone_request_write_ordinal', 'keytone_observed_write_count',
                  'device_tick', 'kernel_clock')
        if cycle_serial >= 4:
            scalar += ('native_timer_entry',)
        expected_keys = set(hashes) | set(scalar) | ({'zero_request_sha256', 'known_gain_word'} if kind == 'ff' else set())
        if kind == 'ff' and cycle_serial >= 4 and 'native_timer_inserted_before' in proof:
            expected_keys.add('native_timer_inserted_before')
        _guard(set(proof) == expected_keys
            and all(type(proof.get(k)) is str and len(proof[k]) == 64
                and all(c in '0123456789abcdef' for c in proof[k]) for k in hashes)
            and all(type(proof.get(k)) is int for k in scalar) and proof['cycle_serial'] == cycle_serial
            and proof['keytone_request_write_ordinal'] > 0
            and proof['keytone_observed_write_count'] >= proof['keytone_request_write_ordinal']
            and proof['device_tick'] >= 0 and 0 <= proof['kernel_clock'] <= 0xFFFFFFFF,
            'keytone cycle output request/wait/source proof is incomplete or untyped')
        if cycle_serial >= 4:
            _guard(0 < proof['native_timer_entry'] < 0x100000 and not proof['native_timer_entry'] & 3,
                   'actual native first-wait timer entry is not an aligned ordinary-memory address')
        previous = self._keytone_cycle_outputs
        from .game_midi_request import keytone_serials
        analog = self.snapshot()
        serials = keytone_serials(analog, cycle_serial)
        serials.append(cycle_serial)
        prior_count = 2*(len(serials)-1)
        rows = () if previous is None else previous
        _guard(type(rows) is tuple and len(rows) == prior_count+(kind == 'ff')
            and all(isinstance(row,dict) and set(row)=={'address','width','value','pc','proof'}
                and isinstance(row.get('proof'),dict) and type(row['proof'].get('cycle_serial')) is int
                and row['proof']['cycle_serial']==serials[n//2]
                and type(row['proof'].get('keytone_request_write_ordinal')) is int
                and row['proof']['keytone_request_write_ordinal']>0
                and all(type(row['proof'].get(k)) is str and len(row['proof'][k])==64
                    and all(c in '0123456789abcdef' for c in row['proof'][k]) for k in
                    ('keytone_request_sha256','keytone_sleep_call_sha256'))
                and all(type(row.get(k)) is int and row[k]==v for k,v in
                    dict(address=PORT,width=2,value=0 if n%2==0 else 0xFF,pc=STORE_PC).items())
                for n,row in enumerate(rows)),
            'new output would skip, duplicate or reorder a prior native cycle')
        for n in range(0,prior_count,2):
            z,f = rows[n:n+2]
            _guard(f['proof'].get('zero_request_sha256')==digest(z)
                and all(type(z['proof'].get(k)) is type(f['proof'].get(k))
                    and z['proof'].get(k)==f['proof'].get(k) for k in
                    ('cycle_serial','keytone_request_sha256','keytone_sleep_call_sha256',
                     'keytone_request_write_ordinal')),
                'a retained earlier zero/FF pair lost its separate request/wait identity')
        if kind == 'zero':
            _guard((previous is None if cycle_serial==3 else type(previous) is tuple)
                and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0x1C
                and (not rows or proof['keytone_request_write_ordinal']>rows[-1]['proof'].get('keytone_request_write_ordinal',0)),
                'new zero requires current shutdown1C and a strictly fresh actual request ordinal')
        else:
            _guard(type(previous) is tuple and len(previous) == prior_count+1
                and isinstance(previous[-1], dict) and previous[-1].get('value') == 0
                and isinstance(previous[-1].get('proof'), dict)
                and type(self.backing.get(PORT)) is int and self.backing[PORT] == 0
                and proof.get('zero_request_sha256') == digest(previous[-1])
                and type(proof.get('known_gain_word')) is int
                and (proof['known_gain_word'] == 0x44 or cycle_serial >= 4
                     and proof['known_gain_word'] == self.backing.get(0x80500200) == 0x77)
                and all(proof[k] == previous[-1]['proof'].get(k) for k in
                    ('cycle_serial', 'keytone_request_sha256', 'keytone_sleep_call_sha256', 'keytone_request_write_ordinal'))
                and (cycle_serial == 3 or keytone_wait_timer_pair_matches(previous[-1]['proof'], proof)),
                'new FF requires the exact earlier zero and same native request/first-wait timer')
        _guard(proof['source_analog_history_sha256'] == digest(analog),
               'keytone cycle output source does not match the current untouched analog authority')
        detached = deepcopy(request)
        self._keytone_cycle_outputs = (detached,) if previous is None else (*previous, detached)
        self.backing[PORT] = value  # Authored controls only; reserved readback remains UNKNOWN.

    def record_shutdown_zero(self, *, request):
        """Publish one actual delayed shutdown store without a keytone wait."""
        def digest(value):
            return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        from .analog_shutdown_queued_zero import GAME_EXIT, GAME_START, PREVIEW_END, RELEASED_SHUTDOWN
        from .game_midi_request import keytone_serials, playback_serial
        _guard(self.enabled is True
            and type(request) is dict and set(request)=={'address','width','value','pc','proof'}
            and all(type(request.get(k)) is int and request[k]==v for k,v in
                dict(address=PORT,width=2,value=0,pc=STORE_PC).items()),
            'only one actual delayed native shutdown zero may be published')
        proof=request['proof']
        hashes=('stop_request_sha256','stop_history_sha256','shutdown_history_sha256',
                'source_analog_history_sha256','predecessor_history_sha256')
        fields = set(hashes) | {'cycle_serial', 'native_register_queue_before', 'native_register_queue_after', 'device_tick'}
        game_fields = {'purpose', 'native_am_cursor_after'}
        _guard(type(proof) is dict and (set(proof) == fields
            or set(proof) == fields | game_fields and proof['purpose'] in (GAME_START, GAME_EXIT, PREVIEW_END, RELEASED_SHUTDOWN)
            and type(proof['native_am_cursor_after']) is int and 0 < proof['native_am_cursor_after'] <= 0xFFFFFFFF)
            and all(type(proof.get(k)) is str and len(proof[k])==64
                and all(c in '0123456789abcdef' for c in proof[k]) for k in hashes)
            and type(proof.get('cycle_serial')) is int and proof['cycle_serial']>=4
            and type(proof.get('device_tick')) is int and proof['device_tick']>=0,
            'shutdown zero lacks its actual request/source/queue provenance')
        serial=proof['cycle_serial'];ledger=self._shutdown_cycle_low2;outputs=self._keytone_cycle_outputs
        analog = self.snapshot()
        game_exit = proof.get('purpose') == GAME_EXIT
        completed_serials = keytone_serials(analog, serial)
        _guard((getattr(self, '_game_exit_zero', None) is None and playback_serial(analog) == serial-1)
               if game_exit else self._shutdown_zero is None,
            'only one delayed zero belongs to each native cleanup')
        partial=dict(address=PORT,width=2,value=0x1C,pc=0x081842BC,source_known_value=0x1F,known_mask=0x1F,unknown_mask=0xFFE0)
        _guard(type(ledger) is tuple and len(ledger)==serial-2
            and all(row==dict(cycle_serial=n+3,**partial) and all(type(row[k]) is int for k in row)
                for n,row in enumerate(ledger))
            and type(outputs) is tuple and len(outputs)==2*len(completed_serials)
            and bool(outputs) and outputs[-1]['proof']['cycle_serial']==completed_serials[-1] and outputs[-1]['value']==0xFF
            and type(self.backing.get(PORT)) is int and self.backing[PORT]==0x1C
            and proof['source_analog_history_sha256']==digest(analog),
            'delayed zero cannot replace an old keytone output or incomplete current shutdown clear')
        before,after=proof['native_register_queue_before'],proof['native_register_queue_after']
        _guard(type(before) is list and type(after) is list and len(before)==len(after)==10
            and all(type(v) is int and 0<=v<=0xFFFFFFFF for v in before+after)
            and before[0]==before[1] and before[0]<0xFFFFFFFF,
            'delayed zero has no typed consumed native queue baseline')
        expected=before[:];expected[0]=expected[1]=before[0]+1;index=2+2*(before[0]&3)
        expected[index:index+2]=[PORT,0]
        _guard(after==expected,'delayed zero did not follow its one fresh native enqueue/dequeue')
        if game_exit:
            self._game_exit_zero = deepcopy(request)
        else:
            self._shutdown_zero=deepcopy(request)
        self.backing[PORT]=0  # Authored low5 only; reserved upper11 remain unknown.

    def record_shutdown_audio_ff(self, *, request):
        """Append the one real Feeling_Off FF after the recorded shutdown zero."""
        from .analog_shutdown_audio_ff import checked_publication
        _guard(self.enabled is True and self._shutdown_audio_ff is None,
               'the independent Feeling_Off output authority is disabled or already spent')
        detached=checked_publication(self.snapshot(),self.backing.get(PORT),request)
        self._shutdown_audio_ff=detached
        self.backing[PORT]=0xFF  # Authored bus output; reserved upper11 readback stays unknown.

    def record_shutdown_audio_low2(self, *, request):
        """Append resource99's actual masked output without a fictional Wood cycle."""
        from .shutdown_analog_low2 import checked_publication
        _guard(self.enabled is True and self._shutdown_audio_low2 is None,
            'resource99 partial output authority is disabled or already spent')
        record=checked_publication(self.snapshot(),self.backing.get(PORT),request)
        self._shutdown_audio_low2=record
        self.backing[PORT]=28  # Same-word representative; reserved upper11 remain unknown.

    def record_shutdown_audio_final_zero(self, *, request):
        from .shutdown_final_zero import checked_publication
        _guard(self.enabled is True and self._shutdown_audio_final_zero is None,
            'the distinct resource99 final output authority is disabled or spent')
        record=checked_publication(self.snapshot(),self.backing.get(PORT),request)
        self._shutdown_audio_final_zero=record
        self.backing[PORT]=0  # Authored low5 only; whole physical readback remains unknown.

    def record_voice_dac_route_request(self, *, request):
        """Retain the actual queued13 separately; all old ledgers stay intact."""
        from .voice_dac_route_requests import checked_analog_publication
        _guard(self.enabled is True and self._voice_dac_route is None,
            'the separate voice-DAC route authority is disabled or already captured')
        record=checked_analog_publication(self.snapshot(),self.backing.get(PORT),request)
        self._voice_dac_route=record
        self.backing[PORT]=0x13
        return True

    def record_voice_dac_shutdown_zero(self, *, request):
        """Append the actual no-output CPU zero; retain all previous13 records."""
        from .opaque_voice_dac_shutdown import checked_zero_publication
        _guard(self.enabled is True and self._voice_dac_shutdown is None,
            'the separate voice-DAC shutdown authority is disabled or already captured')
        record=checked_zero_publication(self.snapshot(),self.backing.get(PORT),request)
        self._voice_dac_shutdown=record
        self.backing[PORT]=0  # Known low5 only; upper11 physical lanes stay unknown.
        return True

    def snapshot(self):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification='CONFIRMED queued MCU power-control output; physical analog execution UNKNOWN',
            mcu_power_requests=int(self._request is not None), pending_analog_power_request=self._request is not None,
            captured_request=dict(self._request) if self._request else None,
            authored_configuration_word=self.backing.get(PORT), documented_rw_control_mask=0x1F,
            requested_undocumented_reserved_lanes=0xE0 if self._request else None,
            physical_readback_power_stabilization='UNKNOWN; no full-word readback or ready state supplied',
            audio_samples_dsp_results_interrupts_acknowledgements='unimplemented; none generated',
            future_stop_retry_reconfiguration='unsupported', sequence_pending=False)
        partial = getattr(self, '_partial_low2_clear', None)
        if partial is not None:
            state.update(mcu_partial_low2_clears=1, captured_partial_low2_clear=dict(partial),
                         partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
        queued_zero = getattr(self, '_second_queued_zero', None)
        if queued_zero is not None:
            state.update(mcu_second_queued_zero_requests=1, captured_second_queued_zero=dict(queued_zero),
                         partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
        third_ff = getattr(self, '_third_queued_ff', None)
        if third_ff is not None:
            state.update(mcu_third_queued_ff_requests=1, captured_third_queued_ff=dict(third_ff),
                         partial_control_word=dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
        restart = getattr(self, '_pending_ff_restart', None)
        if restart is not None:
            state.update(mcu_pending_ff_restart_requests=1, captured_pending_ff_restart=dict(restart),
                         partial_control_word=dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
        if self._second_shutdown_low2 is not None:
            state.update(mcu_second_shutdown_low2_clears=1,
                captured_second_shutdown_low2_clear=dict(self._second_shutdown_low2),
                partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
        second_keytone_zero = getattr(self, '_second_keytone_zero', None)
        if second_keytone_zero is not None:
            state.update(mcu_second_keytone_zero_requests=1,
                captured_second_keytone_zero=dict(second_keytone_zero),
                partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
        second_keytone_ff = getattr(self, '_second_keytone_ff', None)
        if second_keytone_ff is not None:
            state.update(mcu_second_keytone_ff_requests=1,
                captured_second_keytone_ff=dict(second_keytone_ff),
                partial_control_word=dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
        shutdown_cycles = getattr(self, '_shutdown_cycle_low2', None)
        if shutdown_cycles is not None:
            state.update(mcu_shutdown_cycle_low2_clears=len(shutdown_cycles),
                captured_shutdown_cycle_low2=[dict(record) for record in shutdown_cycles],
                partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
        cycle_outputs = getattr(self, '_keytone_cycle_outputs', None)
        if cycle_outputs is not None:
            # A later native shutdown clear follows the earlier cycle's FF;
            # retain both ledgers and present the most recent authored controls.
            latest_clear = shutdown_cycles[-1]['cycle_serial'] if shutdown_cycles else 0
            latest_output = cycle_outputs[-1]['proof']['cycle_serial']
            representative = (0x1C if latest_clear > latest_output
                              else cycle_outputs[-1]['value'] & 0x1F)
            state.update(mcu_keytone_cycle_outputs=len(cycle_outputs),
                captured_keytone_cycle_outputs=deepcopy(list(cycle_outputs)),
                partial_control_word=dict(representative=representative,
                                         known_mask=0x1F, unknown_mask=0xFFE0))
        shutdown_zero=getattr(self,'_shutdown_zero',None)
        if shutdown_zero is not None:
            state.update(mcu_shutdown_zero_requests=1,captured_shutdown_zero=deepcopy(shutdown_zero),
                partial_control_word=dict(representative=0,known_mask=0x1F,unknown_mask=0xFFE0))
        shutdown_ff=getattr(self,'_shutdown_audio_ff',None)
        if shutdown_ff is not None:
            state.update(mcu_shutdown_audio_ff_requests=1,captured_shutdown_audio_ff=deepcopy(shutdown_ff),
                partial_control_word=dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0))
        shutdown_low2=getattr(self,'_shutdown_audio_low2',None)
        if shutdown_low2 is not None:
            state.update(mcu_shutdown_audio_low2_clears=1,captured_shutdown_audio_low2=deepcopy(shutdown_low2),
                partial_control_word=dict(representative=28,known_mask=31,unknown_mask=0xFFE0))
        final_zero=getattr(self,'_shutdown_audio_final_zero',None)
        if final_zero is not None:
            state.update(mcu_shutdown_audio_final_zero_requests=1,captured_shutdown_audio_final_zero=deepcopy(final_zero),
                partial_control_word=dict(representative=0,known_mask=31,unknown_mask=0xFFE0))
        voice_route=getattr(self,'_voice_dac_route',None)
        if voice_route is not None:
            state.update(mcu_voice_dac_route_requests=1,captured_voice_dac_route_request=deepcopy(voice_route))
            if type(state['authored_configuration_word'])is int and state['authored_configuration_word']==0x13:
                state['partial_control_word']=dict(representative=0x13,known_mask=0x1F,unknown_mask=0xFFE0)
        voice_shutdown=getattr(self,'_voice_dac_shutdown',None)
        if voice_shutdown is not None:
            state.update(mcu_voice_dac_shutdown_zero_requests=1,
                captured_voice_dac_shutdown_zero_request=deepcopy(voice_shutdown))
            if type(state['authored_configuration_word'])is int and state['authored_configuration_word']==0:
                state['partial_control_word']=dict(representative=0,known_mask=0x1F,unknown_mask=0xFFE0)
        game_power = getattr(self, '_game_midi_power', None)
        if game_power is not None:
            state.update(captured_game_midi_power=deepcopy(game_power),
                partial_control_word=dict(representative=self.backing[PORT] & 31, known_mask=31, unknown_mask=0xFFE0))
        if getattr(self, '_game_exit_zero', None) is not None:
            state['captured_game_exit_zero'] = deepcopy(self._game_exit_zero)
        if getattr(self, '_post_f1_keytone_ff', None) is not None:
            state['captured_post_f1_keytone_ff'] = deepcopy(self._post_f1_keytone_ff)
        return state

    def trace_snapshot(self):
        return self.snapshot()
