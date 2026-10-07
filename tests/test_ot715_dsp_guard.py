"""Isolated mailbox authorization; original copied code, no boot claim or stubs."""
import pytest

from ot715.dsp_guard import DspMailboxGuard
from ot715.dsp_boot_stream import WAKE_START, RADIO_AFTER_WAKE
from ot715.dsp_factory_block import OUTPUT, PACKET_BYTES
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.sound_endpoint import SoundEndpoint
from ot715.sound_cleanup import SoundCleanupGuard
from phoneemu.errors import Trap
from test_ot715_factory_resources import firmware  # noqa: F401


SELF_TEST = 0x030808E6


@pytest.fixture
def guarded(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False))
    mapped_factory_view = machine.read(0x03A00000, len(machine.firmware.data))
    # Isolate the guard after the ordinary low-code copy. These bytes come
    # directly from the external image; no firmware instructions are replaced.
    ranges = (DspMailboxGuard.RANGES + DspMailboxGuard.SETUP_RANGES
              + DspMailboxGuard.SELECTOR_RANGES + DspMailboxGuard.AUDIO_RANGES
              + DspMailboxGuard.PARAMETER_RANGES + DspMailboxGuard.ACTIVATION_RANGES
              + DspMailboxGuard.BOOT_STREAM_RANGES + DspMailboxGuard.STREAM_CONTROL_RANGES
              + DspMailboxGuard.STREAM_DATA_RANGES + DspMailboxGuard.STREAM_STOP_RANGES
              + DspMailboxGuard.STREAM_RELEASE_RANGES + DspMailboxGuard.AUDIO_DISABLE_RANGES
              + DspMailboxGuard.RADIO_RESET_RANGES)
    ranges += tuple((start, end, delta) for start, end, delta in SoundEndpoint.RANGES
                    if start < 0x03000000)
    ranges += SoundCleanupGuard.RANGES
    for start, end, delta in ranges:
        if start < 0x3000000:
            machine.write(start, machine.firmware.data[start + delta:end + delta])
    # Descriptor supplied by native C1E0AE in a real reset run. This fixture
    # isolates authorization, rather than claiming to initialize the DSP.
    machine.write(0x030815A0, bytes.fromhex('00a0fe03b88fff03'))
    machine.write(0x030806D8, bytes.fromhex('fbe0c103'))
    machine.write(0x030806E2, b'\x06\0')
    machine.write(0x0308159C, b'\1\0\1')
    machine.write(0x0307EBF8, b'\0\x80\0\0')
    guard = DspMailboxGuard(machine)
    yield machine, guard
    # The protected factory ARRAY overlay is an intentional mapped view;
    # isolated DSP execution changes neither that view nor physical NOR.
    assert machine.read(0x03A00000, len(machine.firmware.data)) == mapped_factory_view
    assert bytes(machine.flash.data) == machine.firmware.data
    for start, end, delta in ranges:
        assert machine.read(start, end - start) == machine.firmware.data[start + delta:end + delta]
    machine.factory_fallback.close()
    machine.power_idle.close()


def activation_request(machine, guard, *, generation=1):
    """Isolated observed-state fixture; native production is tested separately."""
    block = machine.factory_fallback.dsp_factory_block
    block.completed = generation
    block.active = False
    block.invalid = True
    block.checksum_offset, block.index_count, block.output_count = 63, 16, 8
    machine.write(OUTPUT, PACKET_BYTES)
    machine.write(0x03097922, b'\x3a\x01')
    machine.write(0x0309776E, b'\x15\x01')
    machine.w32(0x0307EB54, machine.factory_fallback.clock_fields[2][0])
    for address, value in ((0x03094FA5, 1), (0x0307EB6C, 1),
                           (0x03080157, 1), (0x03093965, 2)):
        machine.write(address, bytes((value,)))
    for index, (source, value) in enumerate(zip(guard.ACTIVATION_SOURCES, guard.ACTIVATION_BATCH)):
        machine.cpu.set_reg(1, source + 2)
        guard.word_staged(0x06003804 + 4 * index, value)
    machine.cpu.branch(0x6023)


def boot_stream_request(machine, guard):
    """Captured post-activation state; this fixture does not claim native boot."""
    mailbox = machine.dsp_mailbox
    mailbox.activation_batch = guard.ACTIVATION_BATCH
    mailbox.activation_completions = 1
    machine.offline_dsp_sleep.config_omissions = 1
    machine.offline_dsp_sleep.template_omissions = 1
    machine.w32(0x0307EB54, machine.factory_fallback.clock_fields[2][0])
    machine.write(0x03094FA4, b'\1\1')
    machine.write(0x0307EB6C, b'\2')
    machine.write(0x03098714, b'\1\2')
    machine.write(0x0309872B, bytes.fromhex('0058140000ffff000001'))
    machine.write(0x03093DA4, b'\1')
    machine.write(0x03093DA8, b'\6')
    machine.w32(0x03093DAC, 0x3AA)
    machine.w32(0x03093E50, 0x3A7)
    machine.write(0x03093FA4, bytes.fromhex('37040100ba1c0000'))
    machine.write(0x030979EE, bytes.fromhex('f50458140000ff00'))
    for index, (source, value) in enumerate(zip(guard.BOOT_STREAM_SOURCES, guard.BOOT_STREAM_BATCH)):
        machine.cpu.set_reg(1, source + 2)
        guard.word_staged(0x06003804 + 4 * index, value)
    machine.cpu.branch(0x6023)


def stream_control_request(machine, guard):
    """Captured action6 continuation; no synthetic RX or native-boot claim."""
    machine.dsp_mailbox.boot_stream_batch = guard.BOOT_STREAM_BATCH
    machine.dsp_mailbox.boot_stream_completions = 1
    machine.w32(0x0307EB54, machine.factory_fallback.clock_fields[2][0])
    machine.write(0x03094FA4, b'\1\1')
    machine.write(0x0307EB6C, b'\2')
    machine.write(0x03098714, b'\1\3')
    machine.write(0x0309872B, b'\0')
    machine.write(0x03098738, b'\1')
    machine.write(0x03093DA4, b'\0\1')
    machine.write(0x03093DA8, b'\7')
    machine.write(0x03093E49, b'\3')
    machine.w32(0x03093E50, 0x3AB)
    machine.w32(0x03093DAC, 0x3AF)
    machine.write(0x0309797E, b'\x25\2\3\0')
    for index, (source, value) in enumerate(zip(guard.STREAM_CONTROL_SOURCES, guard.STREAM_CONTROL)):
        machine.cpu.set_reg(1, source + 2)
        guard.word_staged(0x06003804 + 4 * index, value)
    machine.cpu.branch(0x6023)


def stream_stop_request(machine, guard):
    """Isolated post-B7/ack checkpoint; native production is tested separately."""
    stream_control_request(machine, guard)
    mailbox, endpoint = machine.dsp_mailbox, guard.sound_endpoint
    mailbox.stream_control, mailbox.stream_control_completions = 3, 1
    mailbox.stream_data_completions = guard.stream_data_consumed = 8
    endpoint.started, endpoint.request_id = True, 0
    endpoint.packets, endpoint.completions, endpoint.acknowledgements = 8, 1, 1
    endpoint.reply_pending = False
    machine.write(0x03098714, b'\1\10')
    machine.write(0x03098733, b'\0')
    machine.write(0x03098738, b'\0')
    machine.write(0x03093DA4, b'\1\1')
    machine.write(0x03093DA8, b'\6')
    machine.w32(0x03093E50, 0x3D1)
    machine.w32(0x03093DAC, 0x3D4)
    machine.write(0x0309797E, b'\x25\2\2\0')
    for index, (source, value) in enumerate(zip(guard.STREAM_CONTROL_SOURCES, guard.STREAM_STOP)):
        machine.cpu.set_reg(1, source + 2)
        guard.word_staged(0x06003804 + 4 * index, value)
    machine.cpu.branch(0x6023)


def stream_release_request(machine, guard):
    """Isolated observed post-stop cleanup checkpoint, not a reset simulation."""
    stream_stop_request(machine, guard)
    guard.stream_stop_consumed = 1
    machine.dsp_mailbox.stream_stop, machine.dsp_mailbox.stream_stop_completions = 2, 1
    machine.write(0x03094FA4, b'\0\1')
    machine.write(0x0307EB6C, b'\1')
    machine.write(0x0309870C, bytes(8))
    machine.write(0x03098714, b'\1\0')
    machine.write(0x03093DA4, bytes(2))
    machine.w32(0x03093E50, 0x3D4)
    machine.w32(0x03093DAC, 0x3D4)
    machine.write(0x03093FA4, b'\x37\4\1\0\xba\x1c\1\0')
    for index, (source, value) in enumerate(zip(guard.STREAM_RELEASE_SOURCES, guard.STREAM_RELEASE)):
        machine.cpu.set_reg(1, source + 2)
        guard.word_staged(0x06003804 + 4 * index, value)
    machine.cpu.branch(0x6023)


def sound_cleanup_request(machine, guard):
    """Successful-copy checkpoint; actual native producer is tested separately."""
    stream_release_request(machine, guard)
    machine.dsp_mailbox.stream_release = guard.STREAM_RELEASE
    machine.dsp_mailbox.stream_release_completions = 1
    pointer = 0x0307ECDE
    cleanup = machine.factory_fallback.sound_cleanup
    cleanup.requests = cleanup.enqueued = 1
    cleanup.candidate = None
    cleanup.queued[:] = [pointer]
    machine.write(0x0307EBF8, b'\0\x83\0\0')
    machine.write(pointer, b''.join(word.to_bytes(2, 'little') for word in guard.SOUND_CLEANUP_BATCH))
    for index, word in enumerate(guard.SOUND_CLEANUP_BATCH):
        machine.cpu.set_reg(1, pointer + 2 * index + 2)
        guard.word_staged(0x06003804 + 4 * index, word)
    machine.cpu.branch(0x6023)


@pytest.mark.parametrize('packet', DspMailboxGuard.COMMANDS)
def test_exact_supported_packet_authorization_changes_no_guest_state(guarded, packet):
    machine, guard = guarded
    machine.write(SELF_TEST, b'\1')
    if packet == guard.ACTIVATION_BATCH:
        activation_request(machine, guard)
    if packet == guard.VOICE_SELECTOR:
        from test_ot715_voice_selector import voice_request
        voice_request(machine, guard)
    if packet == guard.BOOT_STREAM_BATCH:
        boot_stream_request(machine, guard)
    if packet in (WAKE_START, RADIO_AFTER_WAKE):
        # The no-SIM fixtures import this module's shared native-boundary
        # helpers; defer this import until both test modules are initialized.
        from test_ot715_dsp_audio_wake import wake_request, radio_after_wake_request
        request = wake_request if packet == WAKE_START else radio_after_wake_request
        request(machine, guard)
    if packet == guard.STREAM_CONTROL:
        stream_control_request(machine, guard)
    if packet == guard.STREAM_STOP:
        stream_stop_request(machine, guard)
    if packet == guard.STREAM_RELEASE:
        stream_release_request(machine, guard)
    if packet == guard.SOUND_CLEANUP_BATCH:
        sound_cleanup_request(machine, guard)
    if packet in guard.AUDIO_SETUPS:
        machine.write(0x0307EBF8, b''.join(word.to_bytes(2, 'little') for word in packet[1:]))
    if packet == guard.AUDIO_DISABLE:
        # Isolate the later native mode1A/state4 bit15-clear transition.
        # Original production and timer arguments have separate execution tests.
        machine.dsp_mailbox.selector = 6
        machine.dsp_mailbox.audio_setup = (0x8000, 0)
        machine.write(0x0307EB97, b'\x04\x1a')
        machine.write(0x0307EBF8, bytes(4))
        machine.write(0x0307ECEE, b'\x5e\x03\0\0\0\0')
        guard.transmitted_words = {index: (0x0307ECEE + index * 2, value)
                                   for index, value in enumerate(packet)}
        machine.cpu.branch(0x6023)
    if packet == guard.RADIO_RESET:
        # Isolated captured post-producer flags; original template/producer
        # execution and delayed transport are tested in the reset suite.
        machine.write(guard.RADIO_RESET_SOURCE, b'\x34\1')
        machine.write(0x03093996, b'\0')
        machine.write(0x03093998, b'\0')
        machine.w32(0x03093968, 0x03CB9481)
        machine.write(0x03098624, b'\1')
        guard.transmitted_words = {0: (guard.RADIO_RESET_SOURCE, 0x0134)}
        machine.cpu.branch(0x6023)
    if packet in (guard.SOUND_PARAMETER, guard.SOUND_BATCH):
        sound = machine.factory_fallback.sound_resources
        sound.active.update((0, 2))
        sound.signed_queue.append(0x0307EC98)  # Isolated successful-copy fixture.
        guard.transmitted_words = {0: (0x0307EC98, 0x0243), 1: (0x0307EC9A, 0xE100)}
        if packet == guard.SOUND_BATCH:
            guard.transmitted_words = {3: (0x0307EC98, 0x0243), 4: (0x0307EC9A, 0xE100)}
            machine.write(0x0307EBF8, b'\0\x83\0\0')
        machine.cpu.branch(0x6023)
    before_cpu = machine.cpu.snapshot()
    before_ram = machine.read(0x03080000, 0x1000)
    before_devices = machine.devices.snapshot()
    assert guard(packet) is True
    assert guard(list(packet)) is True
    assert machine.cpu.snapshot() == before_cpu
    assert machine.read(0x03080000, 0x1000) == before_ram
    assert machine.devices.snapshot() == before_devices


@pytest.mark.parametrize('flag', [0, 1, 2, 255])
def test_initial_single_word_command_does_not_require_memory_self_test_flag(guarded, flag):
    machine, guard = guarded
    machine.write(SELF_TEST, bytes((flag,)))
    assert guard((0x012B,)) is True
    assert machine.read(SELF_TEST, 1) == bytes((flag,))


@pytest.mark.parametrize('packet', [(0x0437, 1, 0x3024, 1), (0x0336, 1, 0x3023)])
@pytest.mark.parametrize('flag', [0, 2, 255])
def test_memory_operations_require_exact_original_self_test_flag(guarded, packet, flag):
    machine, guard = guarded
    machine.write(SELF_TEST, bytes((flag,)))
    before = machine.cpu.snapshot()
    with pytest.raises(Trap, match='requires the original self-test context'):
        guard(packet)
    assert machine.cpu.snapshot() == before
    assert machine.read(SELF_TEST, 1) == bytes((flag,))


@pytest.mark.parametrize('packet', [(), (0,), (0x012B, 0), (0x012C,),
                                  (0x0437, 1, 0x3024), (0x0437, 1, 0x3024, 2),
                                  (0x0437, 1, 0x3025, 1), (0x0336, 1, 0x3024),
                                  (0x0336, 2, 0x3023), (0x0336, 1, 0x3023, 0)])
def test_unknown_or_changed_packet_stops_without_guest_side_effects(guarded, packet):
    machine, guard = guarded
    machine.write(SELF_TEST, b'\1')
    before = machine.cpu.snapshot()
    with pytest.raises(Trap, match='offline DSP command is not modeled'):
        guard(packet)
    assert machine.cpu.snapshot() == before
    assert machine.read(SELF_TEST, 1) == b'\1'


@pytest.mark.parametrize('address', [0x5808, 0x64A3, 0x03C1C200, 0x03C1C37B,
                                   0x03C25346, 0x03C254DF])
def test_live_instruction_or_literal_change_stops_otherwise_supported_packet(guarded, address):
    machine, guard = guarded
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    before = machine.cpu.snapshot()
    try:
        with pytest.raises(Trap, match='mailbox original code changed'):
            guard((0x012B,))
        assert machine.cpu.snapshot() == before
    finally:
        machine.write(address, original)
    assert guard((0x012B,)) is True


def test_uncopied_low_code_is_rejected_before_authorizing_a_response(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False))
    try:
        guard = DspMailboxGuard(machine)
        with pytest.raises(Trap, match='original code changed at 0x00005808'):
            guard((0x012B,))
    finally:
        machine.factory_fallback.close()
        machine.power_idle.close()


@pytest.mark.parametrize('address', [0x14ABC, 0xC6A4, 0x03CC7BDC, 0x03C1E0AE,
                                   0x030815A0, 0x030815A4])
def test_resource_setup_checks_its_live_original_consumers_and_native_descriptor(guarded, address):
    machine, guard = guarded
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    before = machine.cpu.snapshot()
    try:
        with pytest.raises(Trap, match='resource setup'):
            guard(DspMailboxGuard.RESOURCE_SETUP)
        assert machine.cpu.snapshot() == before
    finally:
        machine.write(address, original)
    assert guard(DspMailboxGuard.RESOURCE_SETUP) is True


def test_resource_setup_does_not_require_the_finished_memory_test_to_stay_active(guarded):
    machine, guard = guarded
    machine.write(SELF_TEST, b'\0')
    assert guard(DspMailboxGuard.RESOURCE_SETUP) is True


@pytest.mark.parametrize('address', [0x03C1A080, 0x31808, 0x03CD8C16,
                                   0x030806E2, 0x030806E3, 0x030806D8,
                                   0x0308159C, 0x0308159E])
def test_selector_rejects_changed_code_or_missing_original_pending_request(guarded, address):
    machine, guard = guarded
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    before = machine.cpu.snapshot()
    try:
        with pytest.raises(Trap, match='DSP selector'):
            guard(DspMailboxGuard.SELECTOR)
        assert machine.cpu.snapshot() == before
    finally:
        machine.write(address, original)
    assert guard(DspMailboxGuard.SELECTOR) is True


@pytest.mark.parametrize('address', [0x03C02A94, 0x03C02B6C, 0x03C02CE0,
                                   0x03C03086, 0x03C03408, 0x03C464D8,
                                   0x0307EBF8, 0x0307EBFA])
def test_audio_setup_checks_native_packet_producer_timer_and_configuration(guarded, address):
    machine, guard = guarded
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    before = machine.cpu.snapshot()
    try:
        with pytest.raises(Trap, match='DSP audio setup'):
            guard(DspMailboxGuard.AUDIO_SETUP)
        assert machine.cpu.snapshot() == before
    finally:
        machine.write(address, original)
    assert guard(DspMailboxGuard.AUDIO_SETUP) is True


def test_strict_machine_cannot_install_mailbox_adapter(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=False))
    assert machine.factory_fallback is None
    before = machine.cpu.snapshot()
    with pytest.raises(Trap, match='requires the exact-image factory guard'):
        DspMailboxGuard(machine)
    assert machine.cpu.snapshot() == before


@pytest.mark.parametrize('mutation', ['missing-producer', 'source', 'packet', 'caller', 'literal', 'timer', 'queue'])
def test_signed_parameter_requires_observed_producer_and_unchanged_native_contract(guarded, mutation):
    machine, guard = guarded
    sound = machine.factory_fallback.sound_resources
    sound.active.update((0, 2))
    sound.signed_queue.append(0x0307EC98)
    guard.transmitted_words = {0: (0x0307EC98, 0x0243), 1: (0x0307EC9A, 0xE100)}
    machine.cpu.branch(0x6023)
    assert guard(guard.SOUND_PARAMETER)
    address = {'caller': 0x03C052C8, 'literal': 0x03C02B64, 'timer': 0x03C02CE0,
               'queue': 0x5754}.get(mutation)
    original = machine.read(address, 1) if address is not None else None
    if mutation == 'source':
        guard.transmitted_words[1] = (0x0307EC9C, 0xE100)
    elif mutation == 'packet':
        guard.transmitted_words[1] = (0x0307EC9A, 0xE101)
    elif address is None:
        sound.signed_queue.clear()
    else:
        machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='sound parameter|native code changed'):
            guard(guard.SOUND_PARAMETER)
    finally:
        if address is not None:
            machine.write(address, original)


@pytest.mark.parametrize('slot', [0x0307EC98, 0x0307EF88])
@pytest.mark.parametrize('batch', [False, True])
def test_signed_packet_authorization_survives_queue_wrap_and_state_changes_but_cannot_replay(guarded, slot, batch):
    machine, guard = guarded
    sound = machine.factory_fallback.sound_resources
    sound.signed_queue.append(slot)
    packet = guard.SOUND_BATCH if batch else guard.SOUND_PARAMETER
    offset = 3 if batch else 0
    if batch:
        machine.write(0x0307EBF8, b'\0\x83\0\0')
    for index, value in enumerate(packet):
        machine.cpu.set_reg(1, slot + 2 * (index - offset) + 2)
        guard.word_staged(0x06003804 + 4 * index, value)
    # The original wrap path resets the consumer before publishing the header.
    machine.write(0x0307EF94, (0x0307EC98).to_bytes(4, 'little'))
    machine.cpu.branch(0x6023)
    guard.staged(packet)
    assert not sound.signed_queue
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(packet)
    machine.write(0x0307EB98, b'\x0c')
    machine.write(0x0307EBF8, b'NEXT')
    machine.write(0x0307EC98, b'USED')  # Queue storage can be reused after TX copy.
    machine.cpu.branch(0x63C3)
    assert guard(packet)
    guard.completed(packet)
    machine.cpu.branch(0x6023)
    with pytest.raises(Trap, match='lacks its original'):
        guard(packet)


def test_activation_generation_is_consumed_once_and_survives_native_queue_reuse(guarded):
    machine, guard = guarded
    activation_request(machine, guard)
    packet = guard.ACTIVATION_BATCH
    guard.staged(packet)
    assert guard.activation_consumed == 1 and guard.activation_inflight == (packet, 1)
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(packet)
    # These are copied words: asynchronous guest code may reuse their sources
    # and release/change activation state before the delayed device completion.
    machine.write(OUTPUT, b'REUSED')
    machine.write(0x03097922, b'XX')
    machine.write(0x0309776E, b'YY')
    machine.write(0x03094FA5, b'\0')
    machine.write(0x0307EB6C, b'\0')
    machine.w32(0x0307EB54, 0)
    machine.factory_fallback.dsp_factory_block.active = True
    machine.cpu.branch(0x63C3)
    assert guard(packet)
    guard.completed(packet)
    assert guard.activation_inflight is None and not guard.transmitted_words
    activation_request(machine, guard)  # Same completed producer cannot replay.
    with pytest.raises(Trap, match='unused native factory-block completion'):
        guard.staged(packet)
    # A new original producer generation permits exactly one new reservation.
    activation_request(machine, guard, generation=2)
    guard.staged(packet)
    assert guard.activation_inflight == (packet, 2)


@pytest.mark.parametrize('mutation', ['source', 'word', 'extra-source', 'caller', 'ARM',
                                     'missing-producer', 'active-producer', 'checksum',
                                     'index-count', 'default-count', 'output', 'precursor',
                                     'final-template', 'activation', 'clock', 'power', 'state'])
def test_activation_rejects_changed_native_source_producer_or_context(guarded, mutation):
    machine, guard = guarded
    activation_request(machine, guard)
    block = machine.factory_fallback.dsp_factory_block
    if mutation == 'source':
        guard.transmitted_words[2] = (OUTPUT + 4, 0xF008)
    elif mutation == 'word':
        guard.transmitted_words[2] = (OUTPUT + 2, 0xF009)
    elif mutation == 'extra-source':
        guard.transmitted_words[13] = (OUTPUT, 0)
    elif mutation == 'caller':
        machine.cpu.branch(0x6025)
    elif mutation == 'ARM':
        machine.cpu.branch(0x6020)
    elif mutation == 'missing-producer':
        block.completed = 0
    elif mutation == 'active-producer':
        block.active = True
    elif mutation == 'checksum':
        block.invalid = False
    elif mutation == 'index-count':
        block.index_count = 15
    elif mutation == 'default-count':
        block.output_count = 7
    else:
        address = {'output': OUTPUT + 6, 'precursor': 0x03097922,
                   'final-template': 0x0309776E, 'activation': 0x03094FA5,
                   'clock': 0x0307EB6C, 'power': 0x03080157, 'state': 0x03093965}[mutation]
        original = machine.read(address, 1)[0]
        machine.write(address, bytes((original ^ 1,)))
    with pytest.raises(Trap, match='DSP activation'):
        guard.staged(guard.ACTIVATION_BATCH)
    assert guard.activation_consumed == 0 and guard.activation_inflight is None


@pytest.mark.parametrize('address', [0x64B4, 0x131BC, 0x132B8, 0x14122, 0x141FA,
                                   0x142EA, 0x14360, 0x14432, 0x145CC,
                                   0x163C2, 0x16440, 0x16C72, 0x2F958,
                                   0x03CC0538, 0x03CC19E8, 0x03CDB5A8,
                                   0x03C02482, 0x03C0B42C, 0x03C39136])
def test_activation_rechecks_original_template_producer_and_sender_code(guarded, address):
    machine, guard = guarded
    activation_request(machine, guard)
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='DSP activation original code changed'):
            guard.staged(guard.ACTIVATION_BATCH)
        assert guard.activation_consumed == 0
    finally:
        machine.write(address, original)


def test_activation_retains_code_and_factory_data_guards_during_delayed_completion(guarded):
    machine, guard = guarded
    activation_request(machine, guard)
    guard.staged(guard.ACTIVATION_BATCH)
    block = machine.factory_fallback.dsp_factory_block
    original = machine.read(block.pointer, 1)
    machine.write(block.pointer, b'\1')
    try:
        with pytest.raises(Trap, match='factory block1401'):
            guard(guard.ACTIVATION_BATCH)
    finally:
        machine.write(block.pointer, original)


@pytest.mark.parametrize('packet', [DspMailboxGuard.ACTIVATION_BATCH[1:],
                                  DspMailboxGuard.ACTIVATION_BATCH[:-1],
                                  (0x013B,) + DspMailboxGuard.ACTIVATION_BATCH[1:],
                                  DspMailboxGuard.ACTIVATION_BATCH[:4] + (1,)
                                  + DspMailboxGuard.ACTIVATION_BATCH[5:]])
def test_activation_exception_does_not_accept_neighboring_packets(guarded, packet):
    machine, guard = guarded
    activation_request(machine, guard)
    # The suffix is valid only after the distinct no-SIM audio wake and its
    # own source layout. This SIM/radio fixture still stages the leading013A.
    reason = ('exact native batch sources' if packet == RADIO_AFTER_WAKE
              else 'offline DSP command is not modeled')
    with pytest.raises(Trap, match=reason):
        guard(packet)
    assert guard.activation_consumed == 0


def test_activation_cannot_complete_without_a_staged_authorization(guarded):
    _, guard = guarded
    with pytest.raises(Trap, match='no reserved authorization'):
        guard.completed(guard.ACTIVATION_BATCH)
