"""The original no-SIM audio wake and startup-stream transfer.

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
WAKE_RANGES = ((0xCCBA, 0xCD4C), (0x14122, 0x1421A),
               (0x1442E, 0x14438), (0x16C72, 0x16C80), (0x2F958, 0x2F968))


def validate_wake_code(guard):
    m = guard.machine
    for start, end in WAKE_RANGES:
        expected = m.firmware.data[start + 0x507188:end + 0x507188]
        if m.read(start, end - start) != expected:
            raise Trap(f'OT715 DSP audio wake original code changed at {start:#010x}')


def validate_wake(guard):
    """Require the original audio-only wake, without fabricating radio setup."""
    m = guard.machine
    mailbox, sleep = m.dsp_mailbox, m.offline_dsp_sleep
    block = m.factory_fallback.dsp_factory_block
    if (m.profile.sim_inserted or m.sim_card is None or m.sim_card.inserted
            or mailbox.activation_completions or mailbox.activation_batch is not None
            or block.completed or block.active or guard.activation_consumed
            or sleep is None or (sleep.config_omissions, sleep.template_omissions) != (0, 0)
            or mailbox.selector != 6 or mailbox.audio_setup != (0x8300, 0)
            or mailbox.sound_parameter != 0xE100
            or m.read(0x03093965, 1) != b'\0'
            or m.read(0x03093996, 1) != b'\0'
            or m.read(0x03094F9E, 1) != b'\0'
            or m.read(0x03097922, 2) != b'\x3a\x01'):
        raise Trap('OT715 DSP audio wake lacks its original no-SIM continuation')


def clock_valid(guard, *, released=False, packet=None):
    """Bind audio clock ownership to the accepted startup path.

    Native CD8D18/CD8E72 selects clock5 when the radio flag03094FA5 is clear,
    otherwise clock4. CC199C/CC193C acquire/release just the audio reference.
    The recognized no-SIM path therefore owns one reference, the radio path two.
    """
    m = guard.machine
    if packet is None:
        packet = m.dsp_mailbox.boot_stream_batch
    if packet not in (START, WAKE_START):
        return False
    mailbox = m.dsp_mailbox
    # The no-SIM task can acquire the radio clock after audio woke the DSP.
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
    if (m.profile.sim_inserted or m.sim_card is None or m.sim_card.inserted
            or mailbox.boot_stream_batch != WAKE_START or mailbox.boot_stream_completions != 1
            or guard.boot_stream_consumed != 1 or guard.boot_stream_inflight is not None
            or not guard.sound_endpoint.started or guard.sound_endpoint.request_id != 0
            or mailbox.activation_completions or mailbox.activation_batch is not None
            or m.read(0x03093996, 1) != b'\1'
            or m.read(0x03094F9E, 1) != b'\0'
            or m.read(0x03094FA4, 2) != b'\1\1'
            or m.read(0x0307EB6C, 1) != b'\2'
            or m.read(0x03098714, 2) != b'\1\3'):
        raise Trap('OT715 DSP radio activation lacks its completed original audio wake')
