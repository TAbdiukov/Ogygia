"""The original audio-before-radio wake and startup-stream transfer.

This is a second, exact native transaction, not a general DSP batch parser.
The radio activation path has a separate clock reference and factory packet;
the audio-only path queues013A immediately before the same startup request.
"""
from phoneemu.errors import Trap
from .dsp_factory_block import PACKET as FACTORY_PACKET


START = (0x0437, 1, 0x1CBA, 0, 0x04F5, 0x1458, 0, 0xFF)
WAKE_START = (0x013A,) + START
RADIO_AFTER_WAKE = FACTORY_PACKET + (0x0115,)
WAKE_SOURCES = (0x03097922,) + tuple(
    base + 2 * index for base in (0x03093FA4, 0x030979EE) for index in range(4))
WAKE_RANGES = (
    # The queue consumer can wake audio directly, independently of card
    # presence: CB2E tests03094F9A, classifies the queued client using the
    # native DSP mode, then CB44 calls14122 (return addressCB49).
    (0xCB14, 0xCB48), (0xCDCC, 0xCDD8), (0x2F408, 0x2F418),
    (0x03CC862C, 0x03CC8674),
    (0xCCBA, 0xCD4C), (0x14122, 0x1421A),
    (0x1442E, 0x14438), (0x16C72, 0x16C80), (0x2F958, 0x2F968),
)


def validate_wake_code(guard):
    m = guard.machine
    for start, end in WAKE_RANGES:
        delta = 0x507188 if start < 0x03000000 else -0x03A00000
        expected = m.firmware.data[start + delta:end + delta]
        if m.read(start, end - start) != expected:
            raise Trap(f'OT715 DSP audio wake original code changed at {start:#010x}')


def validate_wake(guard):
    """Require the original audio-only wake, without fabricating radio setup."""
    m = guard.machine
    mailbox, sleep = m.dsp_mailbox, m.offline_dsp_sleep
    block = m.factory_fallback.dsp_factory_block
    # Native ordering, not the host's card preference, distinguishes this
    # transaction. Inserted-SIM execution can reach exactly the same producer
    # before radio activation when the independent timer domain changes.
    if (m.sim_card is None
            or mailbox.activation_completions or mailbox.activation_batch is not None
            or block.completed or block.active or guard.activation_consumed
            or sleep is None or (sleep.config_omissions, sleep.template_omissions) != (0, 0)
            or mailbox.selector != 6 or mailbox.audio_setup != (0x8300, 0)
            or mailbox.sound_parameter != 0xE100
            or m.read(0x03093965, 1) != b'\0'
            or m.read(0x03093996, 1) != b'\0'
            or m.read(0x03094F9A, 1) != b'\1'
            or m.read(0x03094F9E, 1) != b'\0'
            or m.read(0x03097922, 2) != b'\x3a\x01'):
        raise Trap('OT715 DSP audio wake lacks its original audio-before-radio continuation')


def clock_valid(guard, *, released=False, packet=None):
    """Bind audio clock ownership to the accepted startup path.

    Native CD8D10/CD8E6C selects clock5 when format byte0309872B is zero,
    otherwise clock4. CC199C/CC193C acquire/release just the audio reference.
    The recognized audio-before-radio path owns one reference, the radio path two.
    """
    m = guard.machine
    if packet is None:
        packet = m.dsp_mailbox.boot_stream_batch
    if packet not in (START, WAKE_START):
        return False
    mailbox = m.dsp_mailbox
    # The radio task can acquire its clock after audio woke the DSP.
    # Accept that owner only after its exact native factory activation has
    # been authorized, rather than treating any live flag as sufficient.
    radio_activation = (mailbox.activation_completions == 1
                        and mailbox.activation_batch == RADIO_AFTER_WAKE)
    reserved = guard.activation_inflight
    radio_activation |= reserved is not None and reserved[0] == RADIO_AFTER_WAKE
    radio = int(packet != WAKE_START or radio_activation)
    audio = int(not released)
    return (m.factory_fallback._clock_cache(2)
            and m.read(0x03094FA4, 2) == bytes((audio, radio))
            and m.read(0x0307EB6C, 1) == bytes((audio + radio,)))


def validate_radio_after_wake(guard):
    m, mailbox = guard.machine, guard.machine.dsp_mailbox
    validate_wake_code(guard)
    if guard.calibration_activation():
        return  # Separate original calibration-before-audio ordering.
    if (m.sim_card is None
            or mailbox.boot_stream_batch != WAKE_START or mailbox.boot_stream_completions != 1
            or guard.boot_stream_consumed != 1 or guard.boot_stream_inflight is not None
            or not guard.sound_endpoint.started or guard.sound_endpoint.request_id != 0
            or mailbox.activation_completions or mailbox.activation_batch is not None
            or m.read(0x03093996, 1) != b'\1'
            or m.read(0x03094F9A, 1) != b'\1'
            or m.read(0x03094F9E, 1) != b'\0'
            or m.read(0x03094FA4, 2) != b'\1\1'
            or m.read(0x0307EB6C, 1) != b'\2'
            or not radio_wake_stream_state_valid(guard)):
        raise Trap('OT715 DSP radio activation lacks its completed original audio wake')


def radio_wake_stream_state_valid(guard):
    """Allow factory activation on either side of the native action6 continuation.

    CD8D24 writes state2 before the startup publication; a later action6
    invocation writes state3 at CD8D64 and queues CONTROL. Neither the radio
    producer nor completed WAKE_START requires that later invocation to have
    run. The native action slot is shared and may already hold radio action1.
    """
    m, mailbox, endpoint = guard.machine, guard.machine.dsp_mailbox, guard.sound_endpoint
    state = m.read(0x03098714, 2)
    if state == b'\1\3':
        return True  # Preserve the already-supported post-CONTROL ordering.
    if state != b'\1\2':
        return False
    # This additional ordering is strictly before CONTROL or startup data.
    # Completed wake history is checked by the caller; do not infer it from
    # live flags, manufacture action6, or advance it to state3 ourselves.
    if (mailbox.stream_control is not None or mailbox.stream_control_completions
            or guard.stream_control_consumed or guard.stream_control_inflight is not None
            or mailbox.stream_data_completions or guard.stream_data_consumed
            or guard.stream_data_inflight is not None
            or endpoint.packets or endpoint.payload or endpoint.completions
            or m.read(0x0309872B, 10) != bytes.fromhex('0058140000ffff000001')
            or m.read(0x03093FA4, 8) != bytes.fromhex('37040100ba1c0000')
            or m.read(0x030979EE, 8) != bytes.fromhex('f50458140000ff00')):
        return False
    # The existing boot proof ends just before the later state3 store.
    # Include that unchanged transition too, without accepting CONTROL here.
    transition = (0x03CD8D60, m.firmware.data[0x03CD8D60 - 0x03A00000:
                                           0x03CD8D66 - 0x03A00000])
    for address, expected in (*guard.boot_stream_code, transition):
        if m.read(address, len(expected)) != expected:
            raise Trap(f'OT715 DSP boot stream original code changed at {address:#010x}')
    return True
