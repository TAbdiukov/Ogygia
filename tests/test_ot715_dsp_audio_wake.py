"""Native audio-before-radio sources; transport and musical EOF are separate."""
from dataclasses import replace

import pytest

from ot715.dsp_boot_stream import WAKE_START, WAKE_SOURCES, WAKE_RANGES, RADIO_AFTER_WAKE
from phoneemu.errors import Trap
from test_ot715_dsp_activation import ready
from test_ot715_dsp_guard import (guarded, boot_stream_request, stream_control_request,
                                 activation_request)  # noqa: F401
from test_ot715_dsp_mailbox import stage
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_factory_resources import firmware  # noqa: F401


def wake_request(machine, guard):
    """Isolate the recorded native boundary, not a reset or emulated guest producer."""
    boot_stream_request(machine, guard)
    mailbox = machine.dsp_mailbox
    mailbox.guard = guard
    mailbox.activation_batch = None
    mailbox.activation_completions = 0
    mailbox.selector = 6
    mailbox.audio_setup = (0x8300, 0)
    mailbox.sound_parameter = 0xE100
    machine.offline_dsp_sleep.config_omissions = 0
    machine.offline_dsp_sleep.template_omissions = 0
    machine.write(0x03093965, b'\0')
    machine.write(0x03093996, b'\0')
    machine.write(0x03094F9A, b'\1')
    machine.write(0x03094F9E, b'\0')
    machine.write(0x03094FA4, b'\1\0')
    machine.write(0x0307EB6C, b'\1')
    machine.write(0x03097922, b'\x3a\x01')
    for start, end in WAKE_RANGES:
        if start < 0x03000000:
            machine.write(start, machine.firmware.data[start + 0x507188:end + 0x507188])
    for index, (source, word) in enumerate(zip(WAKE_SOURCES, WAKE_START)):
        machine.cpu.set_reg(1, source + 2)
        guard.word_staged(0x06003804 + 4 * index, word)
    machine.cpu.branch(0x6023)


def test_audio_only_wake_is_three_commands_with_no_transport_receive_result():
    mailbox, timer = ready()
    before = mailbox.replies, mailbox.acknowledgements
    stage(mailbox, WAKE_START)
    mailbox.advance(10)
    assert mailbox.boot_stream_batch is None and mailbox.activation_completions == 0
    for strobe in (0x101, 0x102, 0x109):
        with pytest.raises(Trap, match='publish strobe'):
            mailbox.write(mailbox.CONTROL, 2, strobe)
    mailbox.write(mailbox.CONTROL, 2, 0x103)
    assert mailbox.header >> 8 == 9 and mailbox.boot_stream_completions == 0
    mailbox.advance(1)
    assert mailbox.boot_stream_completions == 0
    mailbox.advance(1)
    assert mailbox.boot_stream_batch == WAKE_START and mailbox.boot_stream_completions == 1
    assert mailbox.activation_completions == 0 and mailbox.activation_batch is None
    assert mailbox.reply is None and mailbox.active is None and mailbox.control == 0
    assert (mailbox.replies, mailbox.acknowledgements) == before
    assert not timer.response_pending and timer.irq.pending == 0


@pytest.mark.parametrize('packet', [WAKE_START[1:] + WAKE_START[:1],
                                   WAKE_START[:5], (0x013B,) + WAKE_START[1:],
                                   WAKE_START + (0,), WAKE_START[:6] + (5209, 0, 255)])
def test_audio_wake_does_not_authorize_other_concatenations(packet):
    mailbox, _ = ready()
    with pytest.raises(Trap, match='unknown command packet'):
        stage(mailbox, packet)
    assert mailbox.boot_stream_completions == 0 and mailbox.activation_completions == 0


def test_exact_audio_wake_guard_reserves_once_and_only_starts_sequence_after_transport(guarded):
    machine, guard = guarded
    wake_request(machine, guard)
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    assert guard(WAKE_START)
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    guard.staged(WAKE_START)
    assert not guard.sound_endpoint.started
    # Mutable producer state is reusable after original publication. Code and
    # exact one-use packet authorization remain checked during transport.
    machine.write(0x03094FA4, b'\0\0')
    assert guard(WAKE_START)
    guard.stream_started(WAKE_START)
    assert guard.sound_endpoint.started and guard.sound_endpoint.request_id == 0
    sources = guard.transmitted_words.copy()
    guard.completed(WAKE_START)
    guard.transmitted_words = sources
    with pytest.raises(Trap, match='first post-activation'):
        guard(WAKE_START)


@pytest.mark.parametrize('inserted', [False, True])
@pytest.mark.parametrize('packet', [WAKE_START, RADIO_AFTER_WAKE])
def test_native_transaction_order_not_host_card_presence_authorizes_wake(guarded, inserted, packet):
    machine, guard = guarded
    request = wake_request if packet == WAKE_START else radio_after_wake_request
    request(machine, guard)
    machine.profile = replace(machine.profile, sim_inserted=inserted)
    machine.sim_card.inserted = inserted
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    assert guard(packet)
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    guard.staged(packet)
    # Changes to mutable native state cannot turn a reserved transfer into a
    # second authorization or alter its existing delayed transport semantics.
    with pytest.raises(Trap, match='already reserved'):
        guard.staged(packet)


@pytest.mark.parametrize('inserted', [False, True])
def test_original_queued_client_calls_audio_wake_with_card_either_present_or_absent(guarded, inserted):
    machine, guard = guarded
    wake_request(machine, guard)
    machine.profile = replace(machine.profile, sim_inserted=inserted)
    machine.sim_card.inserted = inserted
    machine.write(0x03094F9A, b'\0')
    queue, cursor, client = 0x03093DE0, 0x03000080, 0x03093DA6
    machine.w32(queue, cursor)
    machine.write(cursor, b'\6')  # Native DSP-mode0 client requiring a wake.
    machine.cpu.set_reg(1, 0xFF)
    machine.cpu.set_reg(2, queue)
    machine.cpu.set_reg(4, client)
    execute_original(machine, 0xCB14, 0x14122)
    assert machine.cpu.reg(14) == 0xCB49
    assert machine.cpu.reg(0) == 1  # Original03CC862C classification result.
    assert machine.read(client, 2) == b'\6\0'
    assert machine.read(cursor, 1) == b'\xff'
    assert machine.u32(queue) == cursor + 1
    assert machine.read(0x03094F9A, 1) == b'\0'  # Before native14122 runs.


@pytest.mark.parametrize('mode,client,awake', [(0, 1, 0), (0, 8, 0), (2, 6, 0),
                                             (0, 6, 1)])
def test_original_queue_classifier_skips_wake_for_exempt_client_or_awake_dsp(guarded, mode, client, awake):
    machine, guard = guarded
    wake_request(machine, guard)
    machine.write(0x03093996, bytes((mode,)))
    machine.write(0x03094F9A, bytes((awake,)))
    machine.write(0x03093DA6, client.to_bytes(2, 'little'))
    machine.cpu.set_reg(4, 0x03093DA6)
    calls = []
    hook = machine._code_hook(lambda uc, address, size, data: calls.append(address), 0x14122)
    try:
        execute_original(machine, 0xCB2E, 0xCB48)
    finally:
        machine.uc.hook_del(hook)
    assert not calls
    assert machine.read(0x03094F9A, 1) == bytes((awake,))


@pytest.mark.parametrize('index', range(9))
@pytest.mark.parametrize('mutation', ['source', 'value', 'missing'])
def test_audio_wake_requires_every_original_source_word(guarded, index, mutation):
    machine, guard = guarded
    wake_request(machine, guard)
    source, word = guard.transmitted_words[index]
    if mutation == 'missing':
        del guard.transmitted_words[index]
    else:
        guard.transmitted_words[index] = (source + (2 if mutation == 'source' else 0),
                                          word ^ (1 if mutation == 'value' else 0))
    with pytest.raises(Trap, match='exact native batch sources'):
        guard(WAKE_START)
    assert guard.boot_stream_consumed == 0


@pytest.mark.parametrize('kind', ['activation', 'factory', 'omission', 'card', 'state',
                                 'wake_flag', 'awake_flag', 'radio_flag', 'clock_flag',
                                 'refcount', 'template'])
def test_audio_wake_rejects_other_native_paths_and_stale_context(guarded, kind):
    machine, guard = guarded
    wake_request(machine, guard)
    if kind == 'activation':
        machine.dsp_mailbox.activation_completions = 1
    elif kind == 'factory':
        machine.factory_fallback.dsp_factory_block.completed = 1
    elif kind == 'omission':
        machine.offline_dsp_sleep.config_omissions = 1
    elif kind == 'card':
        machine.sim_card = None
    else:
        address, value = {'state': (0x03093965, b'\2'),
                          'wake_flag': (0x03094F9E, b'\1'),
                          'awake_flag': (0x03094F9A, b'\0'),
                          'radio_flag': (0x03094FA5, b'\1'),
                          'clock_flag': (0x03094FA4, b'\0'),
                          'refcount': (0x0307EB6C, b'\2'),
                          'template': (0x03097922, b'\x3b\x01')}[kind]
        machine.write(address, value)
    with pytest.raises(Trap, match='audio-before-radio continuation|clock or action context'):
        guard(WAKE_START)
    assert guard.boot_stream_consumed == 0


@pytest.mark.parametrize('reserved', [False, True])
@pytest.mark.parametrize('address', [0xCD42, 0xCB2E, 0xCB44, 0xCDD4, 0x2F410,
                                   0x03CC862C, 0x03CC8670])
def test_audio_wake_checks_native_producer_code_through_delayed_completion(guarded, reserved, address):
    machine, guard = guarded
    wake_request(machine, guard)
    if reserved:
        guard.staged(WAKE_START)
    original = machine.read(address, 1)
    try:
        machine.write(address, bytes((original[0] ^ 1,)))
        with pytest.raises(Trap, match='audio wake original code changed'):
            guard(WAKE_START)
    finally:
        machine.write(address, original)


def test_native_wake_producer_reserves_exact_template_before_hardware_wake(guarded):
    machine, guard = guarded
    wake_request(machine, guard)
    machine.write(0x030981A4, bytes(0x68))
    machine.cpu.set_reg(5, 1)
    execute_original(machine, 0x141E8, 0x14202)
    assert machine.read(0x030981A4, 2) == b'\1\1'
    assert machine.u32(0x030981A8) == WAKE_SOURCES[0]
    assert machine.read(0x030981AC, 1) == b'\1'
    assert machine.read(WAKE_SOURCES[0], 2) == b'\x3a\x01'
    offset = 0x141E8 + 0x507188
    assert machine.read(0x141E8, 0x1A) == machine.firmware.data[offset:offset + 0x1A]


def test_audio_only_control_keeps_separate_native_clock_ownership(guarded):
    machine, guard = guarded
    stream_control_request(machine, guard)
    machine.dsp_mailbox.boot_stream_batch = WAKE_START
    machine.write(0x03094FA4, b'\1\0')
    machine.write(0x0307EB6C, b'\1')
    assert guard(guard.STREAM_CONTROL)
    machine.write(0x03094FA5, b'\1')
    with pytest.raises(Trap, match='clock or action context'):
        guard(guard.STREAM_CONTROL)


def radio_after_wake_request(machine, guard):
    """Observed delayed factory activation; the DSP was already woken by audio."""
    activation_request(machine, guard)
    machine.dsp_mailbox.boot_stream_batch = WAKE_START
    machine.dsp_mailbox.boot_stream_completions = 1
    guard.boot_stream_consumed = 1
    guard.sound_endpoint.started = True
    guard.sound_endpoint.request_id = 0
    machine.write(0x03093996, b'\1')
    machine.write(0x03094F9A, b'\1')
    machine.write(0x03094F9E, b'\0')
    machine.write(0x03094FA4, b'\1\1')
    machine.write(0x0307EB6C, b'\2')
    machine.write(0x03098714, b'\1\3')
    for start, end in WAKE_RANGES:
        if start < 0x03000000:
            machine.write(start, machine.firmware.data[start + 0x507188:end + 0x507188])
    for index, (source, word) in enumerate(zip(guard.ACTIVATION_SOURCES[1:], RADIO_AFTER_WAKE)):
        machine.cpu.set_reg(1, source + 2)
        guard.word_staged(0x06003804 + index * 4, word)
    machine.cpu.branch(0x6023)


def pending_radio_after_wake_request(machine, guard):
    """Captured factory suffix before the next original action6 invocation."""
    radio_after_wake_request(machine, guard)
    machine.write(0x03098714, b'\1\2')
    machine.write(0x0309872B, bytes.fromhex('0058140000ffff000001'))
    machine.write(0x03093FA4, bytes.fromhex('37040100ba1c0000'))
    machine.write(0x030979EE, bytes.fromhex('f50458140000ff00'))


def test_factory_suffix_can_follow_completed_wake_before_native_control_dispatch(guarded):
    machine, guard = guarded
    pending_radio_after_wake_request(machine, guard)
    # Execute the unchanged state2 store, then the later state3 store, at the
    # exact dispatcher intervals. No replacement return or forced branch.
    machine.write(0x03098715, b'\1')
    execute_original(machine, 0x03CD8D22, 0x03CD8D28)
    assert machine.read(0x03098714, 2) == b'\1\2'
    machine.cpu.branch(0x6023)
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    assert guard(RADIO_AFTER_WAKE)
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    guard.staged(RADIO_AFTER_WAKE)
    assert guard.activation_consumed == 1
    machine.cpu.set_reg(1, 3)
    execute_original(machine, 0x03CD8D60, 0x03CD8D66)
    assert machine.read(0x03098714, 2) == b'\1\3'
    assert guard(RADIO_AFTER_WAKE)  # Reserved transfer survives native progress.
    guard.completed(RADIO_AFTER_WAKE)
    assert guard.activation_inflight is None


@pytest.mark.parametrize('inserted', [False, True])
def test_pending_factory_suffix_uses_native_history_with_either_card_state(guarded, inserted):
    machine, guard = guarded
    pending_radio_after_wake_request(machine, guard)
    machine.profile = replace(machine.profile, sim_inserted=inserted)
    machine.sim_card.inserted = inserted
    assert guard(RADIO_AFTER_WAKE)


@pytest.mark.parametrize('mutation', ['control-value', 'control-completed', 'control-consumed',
                                     'control-inflight', 'data-completed', 'data-consumed',
                                     'data-inflight', 'endpoint-packet', 'endpoint-payload',
                                     'endpoint-completed', 'state0', 'state1', 'state4',
                                     'state8', 'parameters', 'start-template', 'rate-template'])
def test_pending_factory_suffix_rejects_contradictory_stream_history_or_configuration(guarded, mutation):
    machine, guard = guarded
    pending_radio_after_wake_request(machine, guard)
    mailbox, endpoint = machine.dsp_mailbox, guard.sound_endpoint
    if mutation == 'control-value':
        mailbox.stream_control = 3
    elif mutation == 'control-completed':
        mailbox.stream_control_completions = 1
    elif mutation == 'control-consumed':
        guard.stream_control_consumed = 1
    elif mutation == 'control-inflight':
        guard.stream_control_inflight = guard.STREAM_CONTROL
    elif mutation == 'data-completed':
        mailbox.stream_data_completions = 1
    elif mutation == 'data-consumed':
        guard.stream_data_consumed = 1
    elif mutation == 'data-inflight':
        guard.stream_data_inflight = ((0x093C,), 0)
    elif mutation == 'endpoint-packet':
        endpoint.packets = 1
    elif mutation == 'endpoint-payload':
        endpoint.payload = b'\0'
    elif mutation == 'endpoint-completed':
        endpoint.completions = 1
    elif mutation.startswith('state'):
        machine.write(0x03098715, bytes((int(mutation[-1]),)))
    else:
        address = {'parameters': 0x0309872C, 'start-template': 0x03093FA4,
                   'rate-template': 0x030979EE}[mutation]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='completed original audio wake'):
        guard(RADIO_AFTER_WAKE)
    assert guard.activation_consumed == 0 and guard.activation_inflight is None


@pytest.mark.parametrize('address', [0x03CD8D24, 0x03CD8D64, 0x03CD8EA0, 0x14298])
def test_pending_factory_suffix_rechecks_original_startup_dispatcher_and_producer(guarded, address):
    machine, guard = guarded
    pending_radio_after_wake_request(machine, guard)
    original = machine.read(address, 1)
    try:
        machine.write(address, bytes((original[0] ^ 1,)))
        with pytest.raises(Trap, match='boot stream original code changed'):
            guard(RADIO_AFTER_WAKE)
    finally:
        machine.write(address, original)


def test_factory_activation_can_follow_audio_wake_without_another_wake_or_receive():
    mailbox, timer = ready()
    with pytest.raises(Trap, match='preceding audio-only wake'):
        stage(mailbox, RADIO_AFTER_WAKE)
    mailbox, timer = ready()
    stage(mailbox, WAKE_START)
    mailbox.write(mailbox.CONTROL, 2, 0x103)
    mailbox.advance(2)
    stage(mailbox, RADIO_AFTER_WAKE)
    mailbox.write(mailbox.CONTROL, 2, 0x102)
    assert mailbox.header >> 8 == 12 and mailbox.activation_completions == 0
    mailbox.advance(1)
    assert mailbox.activation_completions == 0
    mailbox.advance(1)
    assert mailbox.activation_batch == RADIO_AFTER_WAKE and mailbox.activation_completions == 1
    assert mailbox.boot_stream_batch == WAKE_START and mailbox.boot_stream_completions == 1
    assert not timer.response_pending and mailbox.reply is None
    with pytest.raises(Trap, match='preceding audio-only wake'):
        stage(mailbox, RADIO_AFTER_WAKE)


def test_native_factory_suffix_consumes_one_unused_factory_generation(guarded):
    machine, guard = guarded
    radio_after_wake_request(machine, guard)
    assert guard(RADIO_AFTER_WAKE)
    guard.staged(RADIO_AFTER_WAKE)
    assert guard.activation_consumed == 1
    # Its original state can advance during the mailbox's two-tick delay.
    machine.write(0x03093996, b'\0')
    assert guard(RADIO_AFTER_WAKE)
    sources = guard.transmitted_words.copy()
    guard.completed(RADIO_AFTER_WAKE)
    guard.transmitted_words = sources
    machine.write(0x03093996, b'\1')
    with pytest.raises(Trap, match='unused native factory-block completion'):
        guard(RADIO_AFTER_WAKE)


@pytest.mark.parametrize('kind', ['startup', 'source', 'factory', 'state', 'clock',
                                 'request', 'card', 'awake_flag'])
def test_factory_suffix_cannot_overtake_wake_or_accept_stale_native_context(guarded, kind):
    machine, guard = guarded
    radio_after_wake_request(machine, guard)
    if kind == 'startup':
        machine.dsp_mailbox.boot_stream_completions = 0
    elif kind == 'source':
        source, word = guard.transmitted_words[0]
        guard.transmitted_words[0] = (source + 2, word)
    elif kind == 'factory':
        machine.factory_fallback.dsp_factory_block.completed = 0
    elif kind == 'request':
        guard.sound_endpoint.request_id = 1
    elif kind == 'card':
        machine.sim_card = None
    elif kind == 'awake_flag':
        machine.write(0x03094F9A, b'\0')
    else:
        machine.write(0x03093996 if kind == 'state' else 0x0307EB6C, b'\0')
    with pytest.raises(Trap, match='completed original audio wake|exact native batch sources|unused native factory'):
        guard(RADIO_AFTER_WAKE)


def test_clock_transition_requires_authorized_factory_suffix_not_a_flag_change(guarded):
    machine, guard = guarded
    stream_control_request(machine, guard)
    machine.dsp_mailbox.boot_stream_batch = WAKE_START
    with pytest.raises(Trap, match='clock or action context'):
        guard(guard.STREAM_CONTROL)
    machine.dsp_mailbox.activation_batch = RADIO_AFTER_WAKE
    machine.dsp_mailbox.activation_completions = 1
    assert guard(guard.STREAM_CONTROL)


@pytest.mark.parametrize('history', [None, (0x0437,), WAKE_START[:-1]])
def test_startup_clock_check_rejects_unknown_or_missing_transaction_history(guarded, history):
    from ot715.dsp_boot_stream import clock_valid
    machine, guard = guarded
    stream_control_request(machine, guard)
    machine.dsp_mailbox.boot_stream_batch = history
    assert not clock_valid(guard)
