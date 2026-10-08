"""Image-specific boundary for the deliberately minimal offline DSP mailbox."""
from phoneemu.errors import Trap
from .dsp_mailbox import DspMailbox
from .sound_endpoint import SoundEndpoint
from .key_sound_stream import KeySoundStream
from .melody_stream import MelodyStream
from .vox_stream import VoxStream
from .radio_resources import RadioTransportGuard
from .shutdown import NativeShutdown
from .dsp_boot_stream import (WAKE_START, WAKE_SOURCES, RADIO_AFTER_WAKE, validate_wake,
                              validate_wake_code, validate_radio_after_wake, clock_valid)
from .dsp_factory_block import OUTPUT as FACTORY_OUTPUT, PACKET as FACTORY_PACKET, PACKET_BYTES


class DspMailboxGuard:
    RESOURCE_SETUP = (0x045D, 4, 0x03FE, 0xA000)
    SELECTOR = (0x027C, 0xFF06)
    VOICE_SELECTOR = DspMailbox.VOICE_SELECTOR
    AUDIO_SETUP = (0x035E, 0x8000, 0)
    AUDIO_DISABLE = (0x035E, 0, 0)
    AUDIO_SETUPS = (AUDIO_SETUP, (0x035E, 0x8300, 0), (0x035E, 0x8304, 0))
    SOUND_PARAMETER = (0x0243, 0xE100)
    SOUND_BATCH = (0x035E, 0x8300, 0) + SOUND_PARAMETER
    SOUND_CLEANUP_BATCH = (0x0243, 0xE0E7, 0x035E, 0x8300, 0)
    ACTIVATION_BATCH = (0x013A,) + FACTORY_PACKET + (0x0115,)
    ACTIVATION_SOURCES = (0x03097922,) + tuple(FACTORY_OUTPUT + 2 * index for index in range(11)) + (0x0309776E,)
    BOOT_STREAM_BATCH = (0x0437, 1, 0x1CBA, 0, 0x04F5, 0x1458, 0, 0xFF)
    BOOT_STREAM_SOURCES = tuple(base + 2 * index for base in (0x03093FA4, 0x030979EE)
                               for index in range(4))
    STREAM_CONTROL = (0x0225, 3)
    STREAM_STOP = (0x0225, 2)
    STREAM_RELEASE = (0x0437, 1, 0x1CBA, 1)
    RADIO_RESET = (0x0134,)
    RADIO_RESET_SOURCE = 0x03097760
    STREAM_RELEASE_SOURCES = tuple(0x03093FA4 + 2 * index for index in range(4))
    STREAM_CONTROL_SOURCES = (0x0309797E, 0x03097980)
    STREAM_DATA_SOURCES = tuple(0x03097982 + 2 * index for index in range(9))
    # Historical no-SIM fixture addresses; runtime follows and pins native
    # allocation links through SoundEndpoint.native_allocation().
    STREAM_CONTROL_OBJECT = 0x0300A994
    STREAM_RING = 0x0300A9A8
    STREAM_BUFFER = 0x030134D0
    STREAM_CAPACITY = 0x01F8
    COMMANDS = ((0x012B,), (0x0437, 1, 0x3024, 1), (0x0336, 1, 0x3023),
                RESOURCE_SETUP, SELECTOR, VOICE_SELECTOR, SOUND_PARAMETER, SOUND_BATCH, ACTIVATION_BATCH,
                RADIO_AFTER_WAKE,
                BOOT_STREAM_BATCH, WAKE_START, STREAM_CONTROL, STREAM_STOP, STREAM_RELEASE,
                SOUND_CLEANUP_BATCH, AUDIO_DISABLE, RADIO_RESET) + AUDIO_SETUPS
    # Copied low code is derived from the original scatterload source, not
    # regenerated from the C representation. Include tables/literal pools.
    RANGES = ((0x5808, 0x64A4, 0x507188),
              (0x03C1C200, 0x03C1C37C, -0x03A00000),
              (0x03C25346, 0x03C254E0, -0x03A00000))
    SETUP_RANGES = ((0x14ABC, 0x14AE4, 0x507188),
                    (0xC6A4, 0xCCB8, 0x507188),
                    (0x03CC7BDC, 0x03CC7D50, -0x03A00000),
                    (0x03C1E0AE, 0x03C1E2B4, -0x03A00000))
    SELECTOR_RANGES = ((0x03C1A080, 0x03C1A374, -0x03A00000),
                       (0x31808, 0x31840, 0x507188),
                       (0x03CD8C16, 0x03CD8C28, -0x03A00000),
                       (0x03CD8C9C, 0x03CD8CA0, -0x03A00000))
    AUDIO_RANGES = ((0x03C02A94, 0x03C02AAE, -0x03A00000),
                    (0x03C02B6C, 0x03C02B70, -0x03A00000),
                    (0x03C02CE0, 0x03C02D26, -0x03A00000),
                    (0x03C02FB0, 0x03C0308C, -0x03A00000),
                    (0x03C03408, 0x03C03418, -0x03A00000),
                    (0x03C464D8, 0x03C46504, -0x03A00000))
    AUDIO_DISABLE_RANGES = AUDIO_RANGES + (
        (0x03C05538, 0x03C055B8, -0x03A00000),
        (0x03C056F4, 0x03C0570C, -0x03A00000),
        (0x03C46938, 0x03C4693C, -0x03A00000),  # Original Thumb handler entry.
        (0x03C413D0, 0x03C413E0, -0x03A00000),
        (0x5754, 0x5808, 0x507188), (0x592C, 0x5948, 0x507188),
        (0xC5F4, 0xC60C, 0x507188), (0x2F338, 0x2F348, 0x507188),
    )
    PARAMETER_RANGES = ((0x5754, 0x5808, 0x507188),
                        (0x592C, 0x5944, 0x507188), (0xC5F4, 0xC60C, 0x507188),
                        (0x03C39130, 0x03C39150, -0x03A00000),
                        (0x03C413D0, 0x03C413E0, -0x03A00000))
    ACTIVATION_RANGES = (
        (0x63B4, 0x64B8, 0x507188),  # Native command count/strobe and literal64B4.
        (0x131BC, 0x132C6, 0x507188), (0x1343C, 0x13450, 0x507188),
        (0x14122, 0x1421A, 0x507188), (0x142EA, 0x14366, 0x507188),
        (0x1442E, 0x14438, 0x507188), (0x145C8, 0x145FC, 0x507188),
        (0x163C2, 0x163EC, 0x507188), (0x1643C, 0x16444, 0x507188),
        (0x16C72, 0x16C80, 0x507188), (0x16CE8, 0x16D14, 0x507188),
        (0x2F808, 0x2F818, 0x507188), (0x2F958, 0x2F968, 0x507188),
        (0x2F998, 0x2F9C8, 0x507188), (0xCCBA, 0xCD3C, 0x507188),
        (0x03C02482, 0x03C02548, -0x03A00000),
        (0x03C0B422, 0x03C0B44A, -0x03A00000),
        (0x03C39130, 0x03C39150, -0x03A00000),
        (0x03CC039A, 0x03CC0400, -0x03A00000),
        (0x03CC0534, 0x03CC0572, -0x03A00000),
        (0x03CC193C, 0x03CC1A84, -0x03A00000),
        (0x03CDB59C, 0x03CDB5CC, -0x03A00000),
        (0x03CDB66C, 0x03CDB69C, -0x03A00000),
    )
    BOOT_STREAM_RANGES = (
        (0x63B4, 0x64B8, 0x507188),
        (0x13080, 0x13214, 0x507188), (0x1343C, 0x13450, 0x507188),
        (0x1421A, 0x14366, 0x507188), (0x145C8, 0x145FC, 0x507188),
        (0x146E2, 0x1471A, 0x507188), (0x149E4, 0x14A04, 0x507188),
        (0x16CE8, 0x16D0C, 0x507188), (0x2F998, 0x2F9B8, 0x507188),
        (0x03C02482, 0x03C02548, -0x03A00000),
        (0x03C39130, 0x03C39150, -0x03A00000),
        (0x03CC193C, 0x03CC1A84, -0x03A00000),
        (0x03CD8530, 0x03CD855C, -0x03A00000),
        (0x03CD85F8, 0x03CD861C, -0x03A00000),
        (0x03CD8B3E, 0x03CD8BA2, -0x03A00000),
        (0x03CD8C68, 0x03CD8C9C, -0x03A00000),
        (0x03CD8CD8, 0x03CD8D60, -0x03A00000),
        (0x03CD8E16, 0x03CD8E26, -0x03A00000),
        (0x03CD8E90, 0x03CD8EB4, -0x03A00000),
        (0x03CDB0CC, 0x03CDB0DC, -0x03A00000),
        (0x03CDB10C, 0x03CDB11C, -0x03A00000),
        (0x03CDB68C, 0x03CDB69C, -0x03A00000),
    )
    STREAM_CONTROL_RANGES = (
        (0x63B4, 0x64B8, 0x507188),
        (0x131BC, 0x132C6, 0x507188), (0x1343C, 0x13450, 0x507188),
        (0x142EA, 0x14366, 0x507188), (0x145C8, 0x145FC, 0x507188),
        (0x1466A, 0x14676, 0x507188), (0x149E4, 0x14A04, 0x507188),
        (0x03C39130, 0x03C39150, -0x03A00000),
        (0x03CD855C, 0x03CD8588, -0x03A00000),
        (0x03CD85F8, 0x03CD8624, -0x03A00000),
        (0x03CD89BC, 0x03CD89E4, -0x03A00000),
        (0x03CD8C68, 0x03CD8C74, -0x03A00000),
        (0x03CD8CD8, 0x03CD8D00, -0x03A00000),
        (0x03CD8D60, 0x03CD8DA8, -0x03A00000),
        (0x03CD8E90, 0x03CD8EC4, -0x03A00000),
        (0x03CDD80C, 0x03CDD90C, -0x03A00000),
        (0x03CDB0CC, 0x03CDB0EC, -0x03A00000),
    )
    STREAM_DATA_RANGES = STREAM_CONTROL_RANGES + (
        (0x14676, 0x14682, 0x507188),
        (0x166A6, 0x166C2, 0x507188), (0x16A88, 0x16A8C, 0x507188),
        (0x16D46, 0x16D5E, 0x507188), (0x16E94, 0x16E98, 0x507188),
        (0x2DBFC, 0x2E0A4, 0x507188), (0x2EEA8, 0x2EEB8, 0x507188),
        (0x03C3D2DC, 0x03C3D2EC, -0x03A00000),
        (0x03CD82D2, 0x03CD83F2, -0x03A00000),
        (0x03CD8468, 0x03CD846C, -0x03A00000),
        (0x03CD89E4, 0x03CD8B3E, -0x03A00000),
        (0x03CD8C74, 0x03CD8C80, -0x03A00000),
        (0x03CD8F32, 0x03CD8FAE, -0x03A00000),
        (0x03CD8FAE, 0x03CD9100, -0x03A00000),
        (0x03CDB12C, 0x03CDB13C, -0x03A00000),
    )
    STREAM_STOP_RANGES = STREAM_CONTROL_RANGES + (
        (0x03CD84FA, 0x03CD8530, -0x03A00000),  # Action7 clears its armed flag before dispatch.
        (0x03CD8530, 0x03CD855C, -0x03A00000),
        (0x03CD8CD8, 0x03CD8D0A, -0x03A00000),  # Includes state8 jump-table entry.
        (0x03CD8DF6, 0x03CD8EEC, -0x03A00000),  # Stop branch, cleanup and literals.
        (0x03CD8FAE, 0x03CD9100, -0x03A00000),  # Feeder returns without rearming in state8.
        (0x03CDB2FC, 0x03CDB30C, -0x03A00000),
        (0x03CDD7D4, 0x03CDD80C, -0x03A00000),  # Original action7 feeder callback table.
    )
    STREAM_RELEASE_RANGES = STREAM_STOP_RANGES + BOOT_STREAM_RANGES + (
        (0x03CD84B8, 0x03CD84C4, -0x03A00000),
        (0x03CD85F8, 0x03CD8600, -0x03A00000),
        (0x03CD8CB4, 0x03CD8CD8, -0x03A00000),
        (0x03CDBA4C, 0x03CDBA5C, -0x03A00000),
    )
    RADIO_RESET_RANGES = (
        (0x131BC, 0x132C6, 0x507188), (0x1343C, 0x13450, 0x507188),
        (0x13A06, 0x13A1A, 0x507188), (0x13CF8, 0x13CFC, 0x507188),
        (0x142EA, 0x14348, 0x507188), (0x145F8, 0x145FC, 0x507188),
        (0x2F848, 0x2F858, 0x507188),
        (0x03CB9646, 0x03CB9706, -0x03A00000),
        (0x03CB99A8, 0x03CB99F0, -0x03A00000),
        (0x03CDB41C, 0x03CDB42C, -0x03A00000),
        (0x03CC193C, 0x03CC199C, -0x03A00000),
        (0x03CC1A70, 0x03CC1A88, -0x03A00000),
        (0x03C39130, 0x03C39150, -0x03A00000),
    )

    def __init__(self, machine):
        if machine.factory_fallback is None:
            raise Trap('OT715 DSP mailbox requires the exact-image factory guard')
        self.machine = machine
        self.code = [(start, machine.firmware.data[start + delta:end + delta])
                     for start, end, delta in self.RANGES]
        self.setup_code = [(start, machine.firmware.data[start + delta:end + delta])
                           for start, end, delta in self.SETUP_RANGES]
        self.selector_code = [(start, machine.firmware.data[start + delta:end + delta])
                              for start, end, delta in self.SELECTOR_RANGES]
        self.audio_code = [(start, machine.firmware.data[start + delta:end + delta])
                           for start, end, delta in self.AUDIO_RANGES]
        self.audio_disable_code = [(start, machine.firmware.data[start + delta:end + delta])
                                   for start, end, delta in self.AUDIO_DISABLE_RANGES]
        self.audio_disable_inflight = None
        self.parameter_code = [(start, machine.firmware.data[start + delta:end + delta])
                               for start, end, delta in self.PARAMETER_RANGES]
        self.activation_code = [(start, machine.firmware.data[start + delta:end + delta])
                                for start, end, delta in self.ACTIVATION_RANGES]
        self.boot_stream_code = [(start, machine.firmware.data[start + delta:end + delta])
                                for start, end, delta in self.BOOT_STREAM_RANGES]
        self.stream_control_code = [(start, machine.firmware.data[start + delta:end + delta])
                                    for start, end, delta in self.STREAM_CONTROL_RANGES]
        self.stream_data_code = [(start, machine.firmware.data[start + delta:end + delta])
                                 for start, end, delta in self.STREAM_DATA_RANGES]
        self.refresh_stream_lifecycle_code()
        self.parameter_inflight = None
        self.activation_inflight = None
        self.activation_calibration_generation = None
        self.activation_consumed = 0
        self.boot_stream_inflight = None
        self.boot_stream_consumed = 0
        self.stream_control_inflight = None
        self.stream_control_consumed = 0
        self.stream_data_inflight = None
        self.stream_data_consumed = 0
        self.stream_data_read_cursor = 0  # This one native startup stream only.
        self.stream_stop_inflight = None
        self.stream_stop_consumed = 0
        self.stream_release_inflight = None
        self.stream_release_consumed = 0
        self.sound_cleanup_inflight = None
        self.sound_cleanup_consumed = 0
        self.radio_reset_inflight = None
        self.radio_reset_consumed = 0
        self.sound_endpoint = SoundEndpoint(machine)
        self.key_sound_stream = KeySoundStream(machine, self)
        self.melody_stream = MelodyStream(machine, self)
        self.vox_stream = VoxStream(machine, self)
        self.radio_transport = RadioTransportGuard(machine, self)
        self.shutdown = NativeShutdown(machine, self)
        self.transmitted_words = {}
        self.voice_selector_inflight = None
        self.voice_selector_complete = False

    def refresh_stream_lifecycle_code(self):
        """Rebuild derived provenance from this runtime and the external image.

        Older complete save states can carry narrower expected-byte caches.
        Rebuilding these two lists never changes native memory, transfer
        authorization or playback history, and keeps current guards active
        after restoring a compatible archive.
        """
        image = self.machine.firmware.data
        self.stream_stop_code = [(start, image[start + delta:end + delta])
                                 for start, end, delta in self.STREAM_STOP_RANGES]
        self.stream_release_code = [(start, image[start + delta:end + delta])
                                    for start, end, delta in self.STREAM_RELEASE_RANGES]

    def refresh_vox_code_provenance(self):
        """Replace saved expected-byte caches with this runtime's originals.

        A saved graph owns native transfers and memory, not the proof used to
        accept that memory. Rebuild each shared code cache consumed by VOX from
        immutable range definitions and the separately verified external image.
        """
        image = self.machine.firmware.data
        for field, ranges in (('code', self.RANGES),
                              ('boot_stream_code', self.BOOT_STREAM_RANGES),
                              ('stream_data_code', self.STREAM_DATA_RANGES)):
            setattr(self, field, [(start, image[start + delta:end + delta])
                                 for start, end, delta in ranges])
        self.refresh_stream_lifecycle_code()
        for endpoint in (self.sound_endpoint, self.vox_stream.cleanup,
                         self.melody_stream.cleanup,
                         self.vox_stream.prestart_cleanup, self.melody_stream.prestart_cleanup):
            endpoint.code = [(start, image[start + delta:end + delta])
                             for start, end, delta in endpoint.RANGES]

    def __call__(self, packet):
        packet = tuple(packet)
        if self.shutdown.handles(packet):
            return self.shutdown.validate(packet, self.transmitted_words)
        if self.radio_transport.handles(packet):
            return self.radio_transport.validate(packet, self.transmitted_words)
        if self.vox_stream.handles(packet):
            return self.vox_stream.validate(packet, self.transmitted_words)
        if self.melody_stream.handles(packet):
            return self.melody_stream.validate(packet, self.transmitted_words)
        if self.key_sound_stream.handles(packet):
            return self.key_sound_stream.validate(packet, self.transmitted_words)
        if packet not in self.COMMANDS and not DspMailbox.is_stream_data(packet):
            raise Trap(f'OT715 offline DSP command is not modeled: {packet!r}')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP mailbox original code changed at {address:#010x}')
        if packet == self.VOICE_SELECTOR:
            return self._voice_selector(packet)
        if packet == self.AUDIO_DISABLE:
            return self._audio_disable(packet)
        if packet == self.RADIO_RESET:
            return self._radio_reset(packet)
        if packet in (self.ACTIVATION_BATCH, RADIO_AFTER_WAKE):
            return self._activation(packet)
        if packet in (self.BOOT_STREAM_BATCH, WAKE_START):
            return self._boot_stream(packet)
        if packet == self.STREAM_CONTROL:
            return self._stream_control(packet)
        if packet == self.STREAM_STOP:
            return self._stream_stop(packet)
        if packet == self.STREAM_RELEASE:
            return self._stream_release(packet)
        if packet == self.SOUND_CLEANUP_BATCH:
            return self._sound_cleanup(packet)
        if DspMailbox.is_stream_data(packet):
            return self._stream_data(packet)
        if packet in (self.SOUND_PARAMETER, self.SOUND_BATCH):
            for address, expected in self.parameter_code:
                if self.machine.read(address, len(expected)) != expected:
                    raise Trap(f'OT715 DSP signed sound parameter original code changed at {address:#010x}')
            sound = self.machine.factory_fallback.sound_resources
            sound.validate()
            if self.parameter_inflight is not None:
                if packet != self.parameter_inflight[0]:
                    raise Trap('OT715 DSP signed sound parameter reserved for a different transfer')
                return True
            cpu = self.machine.cpu
            offset = 3 if packet == self.SOUND_BATCH else 0
            first = self.transmitted_words.get(offset)
            pointer = first[0] if first else None
            expected = {offset: (pointer, 0x0243), offset + 1: (pointer + 2, 0xE100)} if pointer is not None else {}
            observed = {index: item for index, item in self.transmitted_words.items() if index >= offset}
            if (cpu.reg(15) != 0x6022 or pointer not in sound.signed_queue
                    or observed != expected):
                raise Trap('OT715 DSP signed sound parameter lacks its original mode-eleven request')
            if packet == self.SOUND_BATCH:
                self(packet[:3])  # Exact native035E configuration precedes0243.
            return True
        if packet in self.AUDIO_SETUPS:
            for address, expected in self.audio_code:
                if self.machine.read(address, len(expected)) != expected:
                    raise Trap(f'OT715 DSP audio setup original code changed at {address:#010x}')
            if self.machine.read(0x0307EBF8, 4) != b''.join(word.to_bytes(2, 'little') for word in packet[1:]):
                raise Trap('OT715 DSP audio setup native configuration changed')
            return True
        if packet in (self.RESOURCE_SETUP, self.SELECTOR):
            for address, expected in self.setup_code:
                if self.machine.read(address, len(expected)) != expected:
                    raise Trap(f'OT715 DSP resource setup original code changed at {address:#010x}')
            # Original C1E0AE creates this descriptor; C1E0F6 returns its base
            # for CC7BDC's packet. It is not a host-created DSP address range.
            if (self.machine.u32(0x030815A0) != 0x03FEA000
                    or self.machine.u32(0x030815A4) != 0x03FF8FB8):
                raise Trap('OT715 DSP resource setup has an unverified native range descriptor')
            if packet == self.SELECTOR:
                for address, expected in self.selector_code:
                    if self.machine.read(address, len(expected)) != expected:
                        raise Trap(f'OT715 DSP selector original code changed at {address:#010x}')
                # C1A080 retains the request selector, unavailable flag and
                # callback. Require that original queued request throughout
                # delayed completion and the receiver's copy/acknowledgement.
                if (self.machine.read(0x030806E2, 2) != b'\x06\0'
                        or self.machine.u32(0x030806D8) != 0x03C1E0FB
                        or self.machine.read(0x0308159C, 1) != b'\1'
                        or self.machine.read(0x0308159E, 1) != b'\1'):
                    raise Trap('OT715 DSP selector lacks its original pending request')
            return True
        if packet != (0x012B,) and self.machine.read(0x030808E6, 1) != b'\1':
            raise Trap('OT715 offline DSP memory operation requires the original self-test context')
        return True

    def _voice_selector(self, packet):
        """Admit only the observed mode0 voice request, returning unavailable.

        SOS confirmation and physical112 share native1921 configuration,
        timer1922 and the resource-selector request. This is a DSP selection
        failure response, never a successful offline call or arbitrary selector.
        """
        for address, expected in self.setup_code + self.selector_code + self.parameter_code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 voice selector original code changed at {address:#010x}')
        sound = self.machine.factory_fallback.sound_resources
        sound.validate()
        if self.voice_selector_inflight is not None:
            if self.voice_selector_inflight != packet:
                raise Trap('OT715 voice selector reserved for a different transfer')
            return True
        m, cpu = self.machine, self.machine.cpu
        first = self.transmitted_words.get(0)
        source = first[0] if first else None
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 0x3F != 0x33
                or m.dsp_mailbox.selector != 6
                or m.dsp_mailbox.resource_setup != self.RESOURCE_SETUP[1:]
                or source is None or source & 1 or not 0x0307EC98 <= source <= 0x0307EF90 - 4
                or self.transmitted_words != {i: (source + 2*i, word) for i, word in enumerate(packet)}
                or m.read(source, 4) != bytes.fromhex('7c0207ff')
                or m.read(0x030806E2, 2) != b'\7\0'
                or m.u32(0x030806D8) != 0x03C1E0FB
                or m.read(0x0308159C, 1) != b'\1' or m.read(0x0308159E, 1) != b'\1'
                or m.read(0x0307EB97, 2) != b'\1\0'
                or not {0, 2, 3, 4, 5}.issubset(sound.active) or sound.voice_calibration_loads < 3):
            raise Trap('OT715 voice selector lacks its exact native mode0 request and queue sources')
        return True

    def validate_voice_state(self):
        box = self.machine.dsp_mailbox
        request, complete = self.voice_selector_inflight, self.voice_selector_complete
        if type(complete) is not bool:
            raise ValueError('Saved OT715 voice selector completion is malformed')
        if request is None:
            if complete or self.VOICE_SELECTOR in (box.packet, box.active, box.reply_request):
                raise ValueError('Saved OT715 voice selector lost its authorization')
        elif (request != self.VOICE_SELECTOR or type(request) is not tuple
                or (box.reply_request != request if complete else request not in (box.packet, box.active))):
            raise ValueError('Saved OT715 voice selector ownership is malformed')
        else:
            def malformed():
                raise ValueError('Saved OT715 voice selector lifecycle is malformed')
            sound = self.machine.factory_fallback.sound_resources
            if (box.selector != 6 or box.resource_setup != self.RESOURCE_SETUP[1:]
                    or not {0, 2, 3, 4, 5}.issubset(sound.active) or sound.voice_calibration_loads < 3
                    or type(box.reply_reads) is not set
                    or type(box.ticks) is not int or box.ticks < 0
                    or type(box.sequence) is not int or not 0 <= box.sequence <= 255):
                malformed()
            if complete:
                if (box.packet is not None or box.active is not None or box.due is not None
                        or box.reply != (0x02A8, 0x0107) or type(box.reply) is not tuple
                        or box.control != 0x0201 or box.staged
                        or box.reply_header != 0x200 | ((box.sequence - 1) & 255)
                        or any(type(i) is not int or i not in (0, 1) for i in box.reply_reads)):
                    malformed()
            elif (box.reply is not None or box.reply_request is not None
                    or box.reply_reads or box.staged != {0: 0x027C, 1: 0xFF07}):
                malformed()
            elif box.packet == request:
                if (box.active is not None or box.due is not None
                        or box.header != 0x200 | box.sequence):
                    malformed()
            elif (box.packet is not None or box.control != 0x0101
                    or type(box.due) is not int or box.due < box.ticks
                    or box.header != 0x200 | ((box.sequence - 1) & 255)):
                malformed()

    def _radio_reset(self, packet):
        # Derive provenance from the external image so a restored state cannot
        # carry stale expected code. These checks also survive queue reuse.
        for start, end, delta in self.RADIO_RESET_RANGES:
            if self.machine.read(start, end - start) != self.machine.firmware.data[start + delta:end + delta]:
                raise Trap(f'OT715 DSP radio reset original code changed at {start:#010x}')
        inflight = getattr(self, 'radio_reset_inflight', None)
        if inflight is not None:
            if inflight != packet:
                raise Trap('OT715 DSP radio reset reserved for a different transfer')
            return True
        machine, cpu = self.machine, self.machine.cpu
        if getattr(self, 'radio_reset_consumed', 0):
            raise Trap('OT715 DSP radio reset supports its first native post-startup reset')
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or self.transmitted_words != {0: (self.RADIO_RESET_SOURCE, 0x0134)}
                or machine.read(self.RADIO_RESET_SOURCE, 2) != b'\x34\1'):
            raise Trap('OT715 DSP radio reset lacks its exact original template source')
        # Original CB9646 clears both flags, calls the one-word producer and
        # installs CB9481 as the next native callback. low13A06 sets98624.
        # No general radio operation is inferred from the command value alone.
        if (machine.read(0x03093996, 1) != b'\0'
                or machine.read(0x03093998, 1) != b'\0'
                or machine.u32(0x03093968) != 0x03CB9481
                or machine.read(0x03098624, 1) != b'\1'):
            raise Trap('OT715 DSP radio reset lacks its original reset callback and flags')
        return True

    def _audio_disable(self, packet):
        for address, expected in self.audio_disable_code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP audio disable original code changed at {address:#010x}')
        if self.audio_disable_inflight is not None:
            if self.audio_disable_inflight != packet:
                raise Trap('OT715 DSP audio disable reserved for a different transfer')
            return True
        machine, cpu = self.machine, self.machine.cpu
        mailbox = machine.dsp_mailbox
        # Native C05580..C05592 clears bit15 and queues the current two words.
        # Restrict the new policy to the observed mode1A/state4 transition from
        # its previously completed8000 configuration. It does not authorize
        # arbitrary zero packets or other masked audio-table configurations.
        if (mailbox is None or mailbox.selector != 6 or mailbox.audio_setup != (0x8000, 0)
                or machine.read(0x0307EB97, 2) != b'\x04\x1a'
                or machine.read(0x0307EBF8, 4) != bytes(4)):
            raise Trap('OT715 DSP audio disable lacks its native prior configuration and state')
        first = self.transmitted_words.get(0)
        source = first[0] if first else None
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or source is None or source & 1 or not 0x0307EC98 <= source <= 0x0307EF90 - 6
                or self.transmitted_words != {
                    index: (source + index * 2, value) for index, value in enumerate(packet)}
                or machine.read(source, 6) != b'\x5e\x03\0\0\0\0'):
            raise Trap('OT715 DSP audio disable lacks its original native queue sources')
        return True

    def unconfigured_activation(self):
        """Prove the observed radio-first request before any audio configuration.

        Original CCBA mode1 reaches CD28/14122 and CD34/1379C using radio
        flags; it does not await035E/0243. Independent device timing exposed
        this original order. Exact audio state and radio-only clock ownership
        bound this addition; partially configured or later requests still stop.
        """
        m, mailbox = self.machine, self.machine.dsp_mailbox
        for address, expected in self.audio_code:
            if m.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP unconfigured activation original audio code changed at {address:#010x}')
        start, end = 0xCCBA, 0xCD3C
        if m.read(start, end-start) != m.firmware.data[0x507188+start:0x507188+end]:
            raise Trap('OT715 DSP unconfigured activation original radio branch changed')
        return (mailbox.audio_setup is None and mailbox.sound_parameter is None
                and not mailbox.activation_completions and mailbox.activation_batch is None
                and not self.activation_consumed and self.activation_inflight is None
                and not mailbox.boot_stream_completions and mailbox.boot_stream_batch is None
                and not mailbox.stream_control_completions and mailbox.stream_control is None
                and not mailbox.stream_data_completions and mailbox.stream_data is None
                and not self.sound_endpoint.started
                and m.read(0x0307EB97, 2) == b'\x04\x1a'
                and m.read(0x0307EBF8, 4) == bytes(4)
                and m.read(0x03094FA4, 2) == b'\0\1'
                and m.read(0x0307EB6C, 1) == b'\1'
                and m.read(0x03094F9A, 1) == b'\1'
                and m.read(0x03093996, 1) == b'\1'
                and m.read(0x03098714, 2) == bytes(2))

    def _activation(self, packet):
        for address, expected in self.activation_code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP activation original code changed at {address:#010x}')
        fallback = self.machine.factory_fallback
        block = fallback.dsp_factory_block
        block.validate()
        if self.activation_inflight is not None:
            if self.activation_inflight[0] != packet:
                raise Trap('OT715 DSP activation authorization reserved for a different transfer')
            if (self.activation_calibration_generation is not None
                    and not self.calibration_activation()):
                raise Trap('OT715 DSP calibration-origin activation reservation changed')
            return True
        cpu = self.machine.cpu
        sources = self.ACTIVATION_SOURCES[1:] if packet == RADIO_AFTER_WAKE else self.ACTIVATION_SOURCES
        expected = dict(enumerate(zip(sources, packet)))
        # The native sender has already drained/reused its queue descriptors.
        # Bind what its original sparse-window stores actually transmitted,
        # not the current producer/consumer indices or guessed contiguous RAM.
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or self.transmitted_words != expected):
            raise Trap('OT715 DSP activation lacks its exact native batch sources')
        if packet == RADIO_AFTER_WAKE:
            validate_radio_after_wake(self)
        if (block.completed <= self.activation_consumed or block.active or not block.invalid
                or (block.checksum_offset, block.index_count, block.output_count) != (63, 16, 8)):
            raise Trap('OT715 DSP activation lacks an unused native factory-block completion')
        if (self.machine.read(FACTORY_OUTPUT, len(PACKET_BYTES)) != PACKET_BYTES
                or self.machine.read(self.ACTIVATION_SOURCES[0], 2) != b'\x3a\x01'
                or self.machine.read(self.ACTIVATION_SOURCES[-1], 2) != b'\x15\x01'):
            raise Trap('OT715 DSP activation native factory packet or templates changed')
        if (not fallback._clock_cache(2)
                or self.machine.read(0x03094FA5, 1) != b'\1'
                or self.machine.read(0x0307EB6C, 1) == b'\0'
                or self.machine.read(0x03080157, 1) != b'\1'
                or self.machine.read(0x03093965, 1) != b'\2'):
            raise Trap('OT715 DSP activation lacks its original activation and clock context')
        return True

    def calibration_activation(self):
        return self.radio_transport.calibration_activation()

    def staged(self, packet):
        if self.shutdown.handles(packet):
            self.shutdown.submitted(packet, self.transmitted_words)
            return
        if self.radio_transport.handles(packet):
            self.radio_transport.submitted(packet, self.transmitted_words)
            return
        if tuple(packet) == self.VOICE_SELECTOR:
            self(packet)
            if self.voice_selector_inflight is not None:
                raise Trap('OT715 voice selector authorization already reserved')
            self.voice_selector_inflight = tuple(packet)
            self.voice_selector_complete = False
        if self.vox_stream.handles(packet):
            self.vox_stream.submitted(packet, self.transmitted_words)
            return
        if self.melody_stream.handles(packet):
            self.melody_stream.submitted(packet, self.transmitted_words)
            return
        if self.key_sound_stream.handles(packet):
            self.key_sound_stream.submitted(packet, self.transmitted_words)
            return
        if tuple(packet) == self.RADIO_RESET:
            self(packet)
            if getattr(self, 'radio_reset_inflight', None) is not None:
                raise Trap('OT715 DSP radio reset authorization already reserved')
            self.radio_reset_consumed = 1
            self.radio_reset_inflight = tuple(packet)
        if tuple(packet) == self.AUDIO_DISABLE:
            self(packet)
            if self.audio_disable_inflight is not None:
                raise Trap('OT715 DSP audio disable authorization already reserved')
            self.audio_disable_inflight = tuple(packet)
        if tuple(packet) == self.SOUND_CLEANUP_BATCH:
            self(packet)
            if self.sound_cleanup_inflight is not None:
                raise Trap('OT715 DSP sound cleanup authorization already reserved')
            pointer = self.transmitted_words[0][0]
            self.machine.factory_fallback.sound_cleanup.reserve(pointer)
            self.sound_cleanup_consumed = 1
            self.sound_cleanup_inflight = tuple(packet)
        if tuple(packet) == self.STREAM_RELEASE:
            self(packet)
            if self.stream_release_inflight is not None:
                raise Trap('OT715 DSP stream release authorization already reserved')
            self.stream_release_consumed = 1
            self.stream_release_inflight = tuple(packet)
        if tuple(packet) == self.STREAM_STOP:
            self(packet)
            if self.stream_stop_inflight is not None:
                raise Trap('OT715 DSP stream stop authorization already reserved')
            self.stream_stop_consumed = 1
            self.stream_stop_inflight = tuple(packet)
        if DspMailbox.is_stream_data(packet):
            self(packet)
            if self.stream_data_inflight is not None:
                raise Trap('OT715 DSP stream data authorization already reserved')
            self.sound_endpoint.bind_allocation(self._startup_stream_allocation())
            self.stream_data_read_cursor = (self.stream_data_read_cursor + 14) % self.STREAM_CAPACITY
            self.stream_data_consumed += 1
            self.stream_data_inflight = tuple(packet)
        if tuple(packet) == self.STREAM_CONTROL:
            self(packet)
            if self.stream_control_inflight is not None:
                raise Trap('OT715 DSP stream control authorization already reserved')
            self.stream_control_consumed = 1
            self.stream_control_inflight = tuple(packet)
        if tuple(packet) in (self.BOOT_STREAM_BATCH, WAKE_START):
            self(packet)
            if self.boot_stream_inflight is not None:
                raise Trap('OT715 DSP boot stream authorization already reserved')
            self.boot_stream_consumed = 1
            self.boot_stream_inflight = tuple(packet)
        if tuple(packet) in (self.ACTIVATION_BATCH, RADIO_AFTER_WAKE):
            calibration = tuple(packet) == RADIO_AFTER_WAKE and self.calibration_activation()
            self(packet)
            if self.activation_inflight is not None:
                raise Trap('OT715 DSP activation authorization already reserved')
            generation = self.machine.factory_fallback.dsp_factory_block.completed
            self.activation_consumed = generation
            self.activation_inflight = (tuple(packet), generation)
            self.activation_calibration_generation = self.radio_transport.copy_generations if calibration else None
        if tuple(packet) in (self.SOUND_PARAMETER, self.SOUND_BATCH):
            self(packet)
            if self.parameter_inflight is not None:
                raise Trap('OT715 DSP signed sound parameter authorization already reserved')
            pointer = self.transmitted_words[3 if tuple(packet) == self.SOUND_BATCH else 0][0]
            self.machine.factory_fallback.sound_resources.signed_queue.remove(pointer)
            self.parameter_inflight = (tuple(packet), pointer)

    def completed(self, packet):
        if self.shutdown.handles(packet):
            self.shutdown.finish(packet)
            self.transmitted_words.clear()
            return
        if self.radio_transport.handles(packet):
            self.radio_transport.finish(packet)
            self.transmitted_words.clear()
            return
        if tuple(packet) == self.VOICE_SELECTOR:
            if self.voice_selector_inflight != tuple(packet) or self.voice_selector_complete:
                raise Trap('OT715 voice selector completion has no reserved authorization')
            # Native reads and acknowledgement still need this permission.
            self.voice_selector_complete = True
        if self.vox_stream.handles(packet):
            self.vox_stream.completed(packet)
            self.transmitted_words.clear()
            return
        if self.melody_stream.handles(packet):
            self.melody_stream.completed(packet)
            self.transmitted_words.clear()
            return
        if self.key_sound_stream.handles(packet):
            self.key_sound_stream.completed(packet)
            self.transmitted_words.clear()
            return
        if tuple(packet) == self.RADIO_RESET:
            if getattr(self, 'radio_reset_inflight', None) != tuple(packet):
                raise Trap('OT715 DSP radio reset completion has no reserved authorization')
            self.radio_reset_inflight = None
        if tuple(packet) == self.AUDIO_DISABLE:
            if self.audio_disable_inflight != tuple(packet):
                raise Trap('OT715 DSP audio disable completion has no reserved authorization')
            self.audio_disable_inflight = None
        if tuple(packet) == self.SOUND_CLEANUP_BATCH:
            if self.sound_cleanup_inflight != tuple(packet):
                raise Trap('OT715 DSP sound cleanup completion has no reserved authorization')
            self.machine.factory_fallback.sound_cleanup.complete()
            self.sound_cleanup_inflight = None
        if tuple(packet) == self.STREAM_RELEASE:
            if self.stream_release_inflight != tuple(packet):
                raise Trap('OT715 DSP stream release completion has no reserved authorization')
            self.stream_release_inflight = None
        if tuple(packet) == self.STREAM_STOP:
            if self.stream_stop_inflight != tuple(packet):
                raise Trap('OT715 DSP stream stop completion has no reserved authorization')
            self.stream_stop_inflight = None
        if DspMailbox.is_stream_data(packet):
            if self.stream_data_inflight != tuple(packet):
                raise Trap('OT715 DSP stream data completion has no reserved authorization')
            self.stream_data_inflight = None
        if tuple(packet) == self.STREAM_CONTROL:
            if self.stream_control_inflight != tuple(packet):
                raise Trap('OT715 DSP stream control completion has no reserved authorization')
            self.stream_control_inflight = None
        if tuple(packet) in (self.BOOT_STREAM_BATCH, WAKE_START):
            if self.boot_stream_inflight != tuple(packet):
                raise Trap('OT715 DSP boot stream completion has no reserved authorization')
            self.boot_stream_inflight = None
        if tuple(packet) in (self.ACTIVATION_BATCH, RADIO_AFTER_WAKE):
            if self.activation_inflight is None or self.activation_inflight[0] != tuple(packet):
                raise Trap('OT715 DSP activation completion has no reserved authorization')
            self.activation_inflight = None
            self.activation_calibration_generation = None
        if tuple(packet) in (self.SOUND_PARAMETER, self.SOUND_BATCH):
            if self.parameter_inflight is None or self.parameter_inflight[0] != tuple(packet):
                raise Trap('OT715 DSP signed sound parameter completion has no reserved authorization')
            self.machine.factory_fallback.sound_resources.parameter_completed(self.parameter_inflight[1])
            self.parameter_inflight = None
        self.transmitted_words.clear()

    def _boot_stream(self, packet):
        for address, expected in self.boot_stream_code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP boot stream original code changed at {address:#010x}')
        if packet == WAKE_START:
            # Code provenance is rechecked during delayed completion too.
            # Mutable wake/clock flags are only checked before reservation.
            validate_wake_code(self)
        calibration_order = (packet == self.BOOT_STREAM_BATCH
                             and self.machine.dsp_mailbox.activation_batch == RADIO_AFTER_WAKE)
        calibration_start = calibration_order and self.radio_transport.calibration_start()
        if calibration_order and not calibration_start:
            raise Trap('OT715 DSP boot stream lacks its completed original calibration continuation')
        # Sources and mutable native action/queue state can be reused after
        # publication. Retain one authorization across the device delay.
        if self.boot_stream_inflight is not None:
            if self.boot_stream_inflight != packet:
                raise Trap('OT715 DSP boot stream authorization reserved for a different transfer')
            return True
        machine, cpu = self.machine, self.machine.cpu
        sources = WAKE_SOURCES if packet == WAKE_START else self.BOOT_STREAM_SOURCES
        expected = dict(enumerate(zip(sources, packet)))
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or self.transmitted_words != expected):
            raise Trap('OT715 DSP boot stream lacks its exact native batch sources')
        mailbox, sleep = machine.dsp_mailbox, machine.offline_dsp_sleep
        if self.boot_stream_consumed or mailbox is None or mailbox.boot_stream_completions != 0:
            raise Trap('OT715 DSP boot stream requires its first post-activation offline continuation')
        if packet == WAKE_START:
            validate_wake(self)
        elif not calibration_start and (sleep is None or mailbox.activation_completions != 1
              or mailbox.activation_batch != self.ACTIVATION_BATCH
              or (sleep.config_omissions, sleep.template_omissions) != (1, 1)):
            raise Trap('OT715 DSP boot stream requires its first post-activation offline continuation')
        if (not clock_valid(self, packet=packet)
                or machine.read(0x03098714, 2) != b'\1\2'
                or machine.read(0x0309872B, 10) != bytes.fromhex('0058140000ffff000001')
                or machine.read(0x03093DA4, 1) != b'\1'
                or machine.read(0x03093DA8, 1) != b'\6'
                or machine.u32(0x03093DAC) != (machine.u32(0x03093E50) + 3) % 0x297000
                or machine.read(0x03093FA4, 8) != bytes.fromhex('37040100ba1c0000')
                or machine.read(0x030979EE, 8) != bytes.fromhex('f50458140000ff00')):
            raise Trap('OT715 DSP boot stream native configuration, clock or action context differs')
        return True

    def _stream_control(self, packet):
        for address, expected in self.stream_control_code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP stream control original code changed at {address:#010x}')
        # The native action and template can advance during transport. Reserve
        # this one observed publication, without requiring stale live state.
        if self.stream_control_inflight is not None:
            if self.stream_control_inflight != packet:
                raise Trap('OT715 DSP stream control authorization reserved for a different transfer')
            return True
        machine, cpu = self.machine, self.machine.cpu
        expected = dict(enumerate(zip(self.STREAM_CONTROL_SOURCES, packet)))
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or self.transmitted_words != expected):
            raise Trap('OT715 DSP stream control lacks its exact native sources')
        mailbox = machine.dsp_mailbox
        if (self.stream_control_consumed or mailbox is None
                or mailbox.boot_stream_completions != 1
                or mailbox.boot_stream_batch not in (self.BOOT_STREAM_BATCH, WAKE_START)
                or mailbox.stream_control_completions != 0):
            raise Trap('OT715 DSP stream control requires its first native stream continuation')
        frame = machine.u32(0x03093E50)
        index = machine.read(0x03093E49, 1)[0]
        interval = machine.read(0x03CDD80C + index, 1)[0]
        if (not clock_valid(self)
                or machine.read(0x03098714, 2) != b'\1\3'
                or machine.read(0x0309872B, 1) != b'\0'
                or machine.read(0x03098738, 1) != b'\1'
                or machine.read(0x03093DA4, 2) != b'\0\1'
                or machine.read(0x03093DA8, 1) != b'\7'
                or frame >= 0x297000
                or machine.u32(0x03093DAC) != (frame + interval) % 0x297000
                or machine.read(0x0309797E, 4) != b'\x25\2\3\0'):
            raise Trap('OT715 DSP stream control native configuration, clock or action context differs')
        return True

    def _stream_stop(self, packet):
        for address, expected in self.stream_stop_code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP stream stop original code changed at {address:#010x}')
        self.sound_endpoint.validate_code()
        # Preserve this authorization while the native next action can clean up
        # the allocation, flags, clocks and source template during transport.
        if self.stream_stop_inflight is not None:
            if self.stream_stop_inflight != packet:
                raise Trap('OT715 DSP stream stop authorization reserved for a different transfer')
            return True
        machine, cpu = self.machine, self.machine.cpu
        expected = dict(enumerate(zip(self.STREAM_CONTROL_SOURCES, packet)))
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or self.transmitted_words != expected):
            raise Trap('OT715 DSP stream stop lacks its exact native sources')
        mailbox, endpoint = machine.dsp_mailbox, self.sound_endpoint
        if (self.stream_stop_consumed or mailbox is None
                or mailbox.stream_stop_completions != 0
                or mailbox.stream_control_completions != 1 or mailbox.stream_control != 3
                or mailbox.stream_data_completions != 8 or self.stream_data_consumed != 8
                or endpoint.packets != 8 or endpoint.completions != 1
                or endpoint.acknowledgements != 1 or endpoint.reply_pending):
            raise Trap('OT715 DSP stream stop requires its first acknowledged startup completion')
        frame = machine.u32(0x03093E50)
        if (not clock_valid(self)
                or machine.read(0x03098714, 2) != b'\1\10'
                or machine.read(0x0309872B, 1) != b'\0'
                or machine.read(0x03098738, 1) != b'\0'
                or machine.read(0x03098733, 1)[0] != endpoint.request_id
                or machine.read(0x03093DA4, 1) != b'\1'
                # The native feeder can finish during actual playback:
                # 03CD8500 clears action7, and 03CD8FAE returns without
                # rearming it in state8. STOP only queries action6; it does
                # not require action7 still to be pending after B7/ack.
                or machine.read(0x03093DA5, 1)[0] not in (0, 1)
                or machine.read(0x03093DA8, 1) != b'\6'
                or frame >= 0x297000
                or machine.u32(0x03093DAC) != (frame + 3) % 0x297000
                or machine.read(0x0309797E, 4) != b'\x25\2\2\0'):
            raise Trap('OT715 DSP stream stop native configuration, clock or action context differs')
        return True

    def _stream_release(self, packet):
        for address, expected in self.stream_release_code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP stream release original code changed at {address:#010x}')
        self.sound_endpoint.validate_code()
        if self.stream_release_inflight is not None:
            if self.stream_release_inflight != packet:
                raise Trap('OT715 DSP stream release authorization reserved for a different transfer')
            return True
        machine, cpu = self.machine, self.machine.cpu
        expected = dict(enumerate(zip(self.STREAM_RELEASE_SOURCES, packet)))
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or self.transmitted_words != expected):
            raise Trap('OT715 DSP stream release lacks its exact native sources')
        mailbox, endpoint = machine.dsp_mailbox, self.sound_endpoint
        if (self.stream_release_consumed or self.stream_stop_consumed != 1
                or mailbox is None or mailbox.stream_stop_completions != 1
                or mailbox.stream_stop != 2 or mailbox.stream_release_completions != 0
                or mailbox.stream_data_completions != 8 or self.stream_data_consumed != 8
                or endpoint.packets != 8 or endpoint.completions != 1
                or endpoint.acknowledgements != 1 or endpoint.reply_pending):
            raise Trap('OT715 DSP stream release requires its first acknowledged startup cleanup')
        frame = machine.u32(0x03093E50)
        if (not clock_valid(self, released=True)
                or machine.read(0x0309870C, 8) != bytes(8)
                or machine.read(0x03098714, 2) != b'\1\0'
                or machine.read(0x0309872B, 1) != b'\0'
                or machine.read(0x03098738, 1) != b'\0'
                or machine.read(0x03098733, 1)[0] != endpoint.request_id
                or machine.read(0x03093DA4, 2) != b'\0\0'
                or machine.read(0x03093DA8, 1) != b'\6'
                # Both actions have completed. The shared last-scheduled
                # deadline is stale while 1421A's queued template awaits TX;
                # the native release producer never compares it with frame.
                or frame >= 0x297000 or machine.u32(0x03093DAC) >= 0x297000
                or machine.read(0x03093FA4, 8) != b'\x37\4\1\0\xba\x1c\1\0'):
            raise Trap('OT715 DSP stream release native cleanup, clock or action context differs')
        return True

    def _sound_cleanup(self, packet):
        cleanup = self.machine.factory_fallback.sound_cleanup
        cleanup.validate()
        for address, expected in self.audio_code + self.parameter_code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP sound cleanup original code changed at {address:#010x}')
        # Mutable queue slots, event storage and configuration can be reused
        # after publication. The successfully copied native token is one-use.
        if self.sound_cleanup_inflight is not None:
            if self.sound_cleanup_inflight != packet:
                raise Trap('OT715 DSP sound cleanup authorization reserved for a different transfer')
            return True
        machine, cpu = self.machine, self.machine.cpu
        first = self.transmitted_words.get(0)
        pointer = first[0] if first else None
        expected = {index: (pointer + 2 * index, word) for index, word in enumerate(packet)} if pointer is not None else {}
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or pointer is None or not cleanup.QUEUE_BASE <= pointer <= cleanup.QUEUE_END - 10
                or self.transmitted_words != expected or cleanup.queued != [pointer]
                or cleanup.candidate is not None or cleanup.enqueued != 1):
            raise Trap('OT715 DSP sound cleanup lacks its original successful queue sources')
        mailbox, endpoint = machine.dsp_mailbox, self.sound_endpoint
        if (self.sound_cleanup_consumed or mailbox.stream_release_completions != 1
                or mailbox.stream_release != self.STREAM_RELEASE
                or mailbox.sound_cleanup_completions != 0
                or endpoint.completions != 1 or endpoint.acknowledgements != 1
                or endpoint.reply_pending):
            raise Trap('OT715 DSP sound cleanup requires its first completed startup release')
        self(packet[2:])  # Original035E follows the signed cleanup parameter.
        return True

    def _startup_stream_allocation(self):
        try:
            return self.sound_endpoint.native_allocation()
        except Trap as error:
            raise Trap(f'OT715 DSP stream data invalid native allocation: {error}') from error

    def _stream_data(self, packet):
        for address, expected in self.stream_data_code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 DSP stream data original code changed at {address:#010x}')
        if self.stream_data_inflight is not None:
            if self.stream_data_inflight != packet:
                raise Trap('OT715 DSP stream data authorization reserved for a different transfer')
            return True
        if self.sound_endpoint.reply_pending:
            # Native RX copying and acknowledgement outlive the outgoing
            # transfer. Retain its terminal authorization, not stale EOF RAM.
            self.sound_endpoint.validate_reply(packet)
            return True
        machine, cpu = self.machine, self.machine.cpu
        expected = dict(enumerate(zip(self.STREAM_DATA_SOURCES, packet)))
        if (cpu.reg(15) != 0x6022 or cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or self.transmitted_words != expected):
            raise Trap('OT715 DSP stream data lacks its exact native sources')
        mailbox = machine.dsp_mailbox
        if (mailbox is None or mailbox.stream_control_completions != 1
                or mailbox.stream_control != 3
                or mailbox.stream_data_completions != self.stream_data_consumed):
            raise Trap('OT715 DSP stream data lacks its completed native transport sequence')
        control, ring, buffer = self._startup_stream_allocation()
        if self.stream_data_consumed == 0:
            self.sound_endpoint.validate_source()
        descriptor = machine.read(ring, 12)
        capacity, amount, read_cursor, write_cursor = (
            int.from_bytes(descriptor[index:index + 2], 'little') for index in range(0, 8, 2))
        data_pointer = int.from_bytes(descriptor[8:12], 'little')
        previous = self.stream_data_read_cursor
        if (capacity != self.STREAM_CAPACITY or data_pointer != buffer
                or not 0 <= previous < capacity or not 0 <= write_cursor < capacity
                or read_cursor != (previous + 14) % capacity
                or not 0 <= amount <= capacity - 14
                or (write_cursor - read_cursor) % capacity != amount):
            raise Trap('OT715 DSP stream data lacks one bounded native ring consumption')
        payload = b''.join(machine.read(data_pointer + (previous + index) % capacity, 1)
                           for index in range(14))
        observed = b''.join(word.to_bytes(2, 'little') for word in packet[1:-1])
        if payload != observed:
            raise Trap('OT715 DSP stream data differs from the original consumed ring bytes')
        frame = machine.u32(0x03093E50)
        interval = machine.read(0x03CDD80C + machine.read(0x03093E49, 1)[0], 1)[0]
        if (not clock_valid(self)
                or machine.read(0x03098714, 2) != b'\1\3'
                or machine.read(0x0309872B, 1) != b'\0'
                or machine.read(0x03098738, 1) != b'\1'
                or machine.read(0x03093DA4, 2) != b'\0\1'
                or machine.read(0x03093DA8, 1) != b'\7'
                or frame >= 0x297000
                or machine.u32(0x03093DAC) != (frame + interval) % 0x297000):
            raise Trap('OT715 DSP stream data native configuration, clock or action context differs')
        return True

    def stream_started(self, packet):
        self.sound_endpoint.start(packet[1:] if packet == WAKE_START else packet)

    def stream_received(self, packet):
        return self.sound_endpoint.receive(packet)

    def reply_acknowledged(self, packet):
        if tuple(packet) == self.VOICE_SELECTOR:
            if self.voice_selector_inflight != tuple(packet) or not self.voice_selector_complete:
                raise Trap('OT715 voice selector acknowledgement lacks its completed request')
            self.voice_selector_inflight = None
            self.voice_selector_complete = False
            return
        if self.melody_stream.reply_pending and tuple(packet) == self.melody_stream.terminal:
            self.melody_stream.ack(packet)
            return
        if self.key_sound_stream.reply_pending:
            self.key_sound_stream.ack(packet)
            return
        if self.sound_endpoint.reply_pending:
            self.sound_endpoint.ack(packet)

    def word_staged(self, address, value):
        # Original39132 loads[R1],39134 advancesR1,39136 writes the sparse
        # mailbox. Preserve the actual source, including the sender's wrap path.
        index = (address - 0x06003804) // 4
        if index == 0:
            self.transmitted_words.clear()
        self.transmitted_words[index] = (self.machine.cpu.reg(1) - 2, value)
