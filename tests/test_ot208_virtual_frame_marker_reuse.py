"""Each optional virtual frame input needs a newly observed native CPU store."""
import struct

import pytest

from phoneemu.errors import Trap
from ot208 import virtual_frame_marker as virtual
from test_ot208_virtual_frame_marker import context, issue, SP
from test_ot208_virtual_frame_marker_integration import native_machine, run_to, FRAME_SP, READ_SP


PRODUCER_SP = 0x40005C80


def accepted_metadata(context, *, count=10):
    context['sherif']['counts'] = {'writes': count}
    context['sherif']['recent'] = [dict(operation='write', address=virtual.ADDRESS,
                                      width=2, pc=virtual.REQUEST_PC)]


def producer_context(context):
    context['regs'].update({0: 1, 1: 0x1234, 4: 0xBB468, 5: 0xBB4B8,
                            6: 0x50000220, 13: PRODUCER_SP, 15: virtual.REQUEST_PC})
    for offset, value in ((0x14, 0x400017FB), (0x2C, 0x0819A267)):
        struct.pack_into('<I', context['sram'], PRODUCER_SP - 0x40000000 + offset, value)


def consumer_context(context):
    context['regs'].update({0: 0x50000220, 1: virtual.CONSUMER | 1, 3: 0x12,
        4: 0xB9E28, 5: 1, 6: 0x08230D24, 7: 0x08230C28, 13: SP, 14: virtual.SAVED_RETURN})


def observe(context, **changes):
    arguments = dict(address=virtual.ADDRESS, width=2, value=1,
                     pc=virtual.REQUEST_PC, sp=PRODUCER_SP)
    arguments.update(changes)
    return context['model'].observe_native_request(**arguments)


def first_input(context):
    accepted_metadata(context)
    assert issue(context) == virtual.VIRTUAL_VALUE
    assert context['model'].snapshot()['accepted_write_barrier'] == 10
    return context['model']


def fresh_request(context, *, count=11):
    producer_context(context)
    accepted_metadata(context, count=count)
    assert observe(context)
    consumer_context(context)


def test_repeat_default_is_strict_even_with_a_passively_observed_new_request(context):
    model = first_input(context)
    fresh_request(context)
    assert not model.snapshot()['repeated_requests_enabled']
    assert model.snapshot()['pending_request_eligible']
    with pytest.raises(Trap, match='only one exact'):
        issue(context)
    assert model.snapshot()['issued_test_inputs'] == 1
    model.configure_repeated_requests(enabled=True)
    assert issue(context) == 0x1234
    state = model.snapshot()
    assert state['issued_test_inputs'] == 2 and state['observed_native_requests'] == 1
    assert state['consumed_observed_requests'] == 1 and not state['pending_request_eligible']
    assert state['frame_sp'] == SP and state['last_consumer_frame_sp'] == SP
    with pytest.raises(Trap, match='new actual observed'):
        issue(context)


def test_retained_word1_and_reconfiguration_never_infer_or_replay_a_new_request(context):
    model = first_input(context)
    for _ in range(3):
        model.configure_repeated_requests(enabled=True)
        with pytest.raises(Trap, match='new actual observed'):
            issue(context)
    assert model.snapshot()['observed_native_requests'] == 0
    assert context['words'][virtual.ADDRESS] == 1 and context['mask'][0] == 0xFFFF


def test_each_new_accepted_counter_can_supply_at_most_one_same_approved_input(context):
    model = first_input(context)
    model.configure_repeated_requests(enabled=True)
    before = bytes(context['low']), bytes(context['sram']), dict(context['words']), context['mask'][0]
    for count in (11, 12, 17):  # Other accepted native writes may occur between requests.
        fresh_request(context, count=count)
        assert issue(context) == 0x1234
        with pytest.raises(Trap, match='new actual observed'):
            issue(context)
    state = model.snapshot()
    assert state['issued_test_inputs'] == 4
    assert state['observed_native_requests'] == state['consumed_observed_requests'] == 3
    assert state['accepted_write_barrier'] == 17
    # The only fixture RAM changes were its explicit producer saved returns.
    assert bytes(context['low']) == before[0] and context['words'] == before[2]
    assert context['mask'][0] == before[3] and state['physical_dsp_producer'] == 'UNKNOWN'


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(value=0),
    dict(value=True), dict(pc=virtual.REQUEST_PC + 2), dict(pc=float(virtual.REQUEST_PC)),
    dict(address=float(virtual.ADDRESS)), dict(sp=None), dict(sp=PRODUCER_SP + 2),
    dict(sp=0x50000000)])
def test_passive_observation_requires_the_exact_native_bus_event(context, changes):
    model = first_input(context)
    producer_context(context)
    accepted_metadata(context, count=11)
    with pytest.raises(Trap):
        observe(context, **changes)
    assert model.snapshot()['observed_native_requests'] == 0


@pytest.mark.parametrize('failure', ['r0', 'r1', 'r4', 'r5', 'r6', 'sp', 'pc', 'producer', 'producer_source',
    'caller', 'saved_return', 'outer_return', 'owner_active', 'owner_image', 'counter_missing',
    'counter_bool', 'counter_zero', 'counter_replayed', 'recent_missing', 'recent_read',
    'recent_pc', 'recent_address', 'recent_width', 'word', 'mask'])
def test_new_request_needs_copied_producer_frame_and_accepted_authoritative_store(context, failure):
    model = first_input(context)
    producer_context(context)
    accepted_metadata(context, count=11)
    if failure in ('r0', 'r1', 'r4', 'r5', 'r6', 'sp', 'pc'):
        index = {'sp': 13, 'pc': 15}.get(failure, int(failure[1:]) if failure.startswith('r') else None)
        context['regs'][index] ^= 1
    elif failure in ('producer', 'caller', 'saved_return', 'outer_return'):
        address = dict(producer=virtual.PRODUCER, caller=virtual.FRAME_CALLER,
            saved_return=PRODUCER_SP + 0x14, outer_return=PRODUCER_SP + 0x2C)[failure]
        context['sram'][address - 0x40000000] ^= 1
    elif failure == 'producer_source': context['image'][virtual.PRODUCER_SOURCE - 0x08000000] ^= 1
    elif failure == 'owner_active': context['sherif']['active'] = False
    elif failure == 'owner_image': context['sherif']['firmware_sha256'] = '0' * 64
    elif failure.startswith('counter_'):
        if failure == 'counter_missing': del context['sherif']['counts']
        else: context['sherif']['counts']['writes'] = dict(counter_bool=True, counter_zero=0,
                                                          counter_replayed=10)[failure]
    elif failure.startswith('recent_'):
        if failure == 'recent_missing': context['sherif']['recent'] = []
        else:
            key, value = dict(recent_read=('operation', 'read'), recent_pc=('pc', 0),
                recent_address=('address', virtual.ADDRESS + 2), recent_width=('width', 4))[failure]
            context['sherif']['recent'][-1][key] = value
    elif failure == 'word': context['words'][virtual.ADDRESS] = 0
    elif failure == 'mask': context['mask'][0] = 0xFFFE
    with pytest.raises(Trap):
        observe(context)
    assert model.snapshot()['observed_native_requests'] == 0
    assert not model.snapshot()['pending_request_eligible']


def test_duplicate_callback_invalidates_pending_permission_instead_of_counting_another_request(context):
    model = first_input(context)
    fresh_request(context)
    producer_context(context)
    with pytest.raises(Trap, match='duplicate or replayed'):
        observe(context)
    consumer_context(context)
    model.configure_repeated_requests(enabled=True)
    with pytest.raises(Trap, match='new actual observed'):
        issue(context)
    assert model.snapshot()['observed_native_requests'] == 1


def test_superseded_pending_request_cannot_authorize_multiple_future_reads(context):
    model = first_input(context)
    fresh_request(context, count=11)
    fresh_request(context, count=12)
    model.configure_repeated_requests(enabled=True)
    assert issue(context) == 0x1234
    with pytest.raises(Trap, match='new actual observed'):
        issue(context)
    state = model.snapshot()
    assert state['superseded_unconsumed_requests'] == 1
    assert state['observed_native_requests'] == 2 and state['consumed_observed_requests'] == 1


def test_full_consumer_provenance_is_rechecked_before_consuming_a_new_request(context):
    model = first_input(context)
    fresh_request(context)
    model.configure_repeated_requests(enabled=True)
    context['backup']['unknown_bit_mask'] = 0
    with pytest.raises(Trap, match='unknown CALRCOUT'):
        issue(context)
    assert model.snapshot()['issued_test_inputs'] == 1
    assert model.snapshot()['pending_request_eligible']
    context['backup']['unknown_bit_mask'] = 0xE000
    assert issue(context) == 0x1234


def test_owner_counter_cannot_regress_between_request_and_consumer(context):
    model = first_input(context)
    fresh_request(context)
    model.configure_repeated_requests(enabled=True)
    context['sherif']['counts']['writes'] = 10
    with pytest.raises(Trap, match='history regressed'):
        issue(context)
    assert model.snapshot()['issued_test_inputs'] == 1


@pytest.mark.parametrize('value', [0, 1, None, 'yes'])
def test_configuration_requires_a_boolean(context, value):
    with pytest.raises(ValueError, match='explicit boolean'):
        context['model'].configure_repeated_requests(enabled=value)


def test_disabled_component_and_unrelated_stores_do_not_consult_callbacks_or_capture_events(context):
    model = context['model']
    assert model.observe_native_request(virtual.ADDRESS + 2, 2, 1, pc=0, sp=0) is False
    model.enabled = False
    model._sherif = model._read = model._regs = lambda *args: pytest.fail('disabled observer inspected state')
    assert observe(context) is False
    assert model.snapshot()['observed_native_requests'] == 0


def test_held_first_use_upgrade_establishes_only_a_counter_barrier_never_a_request(context):
    model = first_input(context)
    for name in ('_issued_count', '_request_count', '_consumed_requests', '_superseded_requests',
                 '_request', '_request_valid', '_last_owner_write_count', '_request_barrier', '_last_sp'):
        delattr(model, name)
    accepted_metadata(context, count=50)
    model.configure_repeated_requests(enabled=True)
    model.configure_repeated_requests(enabled=True)
    assert model.snapshot()['accepted_write_barrier'] == 50
    assert model.snapshot()['issued_test_inputs'] == 1
    with pytest.raises(Trap, match='new actual observed'):
        issue(context)
    producer_context(context)
    with pytest.raises(Trap, match='duplicate or replayed'):
        observe(context)
    fresh_request(context, count=51)
    assert issue(context) == 0x1234


def test_new_instance_receiving_old_first_use_state_keeps_first_proof_count_and_sp(context):
    first_input(context)
    model = virtual.VirtualFrameMarkerInput(context['image'], enabled=True, **context['args'])
    # The older object predates all reuse fields, so only its original state
    # is copied over the new constructor's defaults.
    model._issued, model._sp = True, SP
    model.configure_repeated_requests()
    assert model.snapshot()['issued_test_inputs'] == 1
    assert model.snapshot()['frame_sp'] == model.snapshot()['last_consumer_frame_sp'] == SP
    assert model.snapshot()['observed_native_requests'] == 0
    assert model.snapshot()['accepted_write_barrier'] == 10


def test_external_native_new_store_then_consumer_reuses_only_with_explicit_option(native_machine):
    machine, _ = native_machine()
    assert machine.virtual_initial_playback_ack is None
    model, memory = machine.virtual_frame_marker, machine.board.sherif
    run_to(machine, virtual.CONSUMER, virtual.SAVED_RETURN & ~1, 'first_input')
    model.configure_repeated_requests()  # Passive observation is active, reuse is not.
    before_words = memory.known_words
    before_shadow = machine.diagnostic_memory_read(0x45A08, 4)
    before_writes = memory.counts['writes']
    for index, count in enumerate((2, 3)):
        for n, value in {0: 99, 1: 0x1234, 4: 0xBB468, 5: 0xBB4B8, 6: 0x50000220,
                         13: FRAME_SP}.items():
            machine.cpu.set_reg(n, value)
        run_to(machine, virtual.REQUEST_PC - 2, virtual.REQUEST_PC + 2, 'actual_new_marker1')
        assert memory.counts['writes'] == before_writes + index + 1
        assert model.snapshot()['pending_request_eligible']
        for n, value in {0: 0x50000220, 1: virtual.CONSUMER | 1, 3: 0x12, 4: 0xB9E28,
                5: 1, 6: 0x08230D24, 7: 0x08230C28, 13: READ_SP + 8,
                14: virtual.SAVED_RETURN}.items():
            machine.cpu.set_reg(n, value)
        if index == 0:
            with pytest.raises(Trap, match='only one exact'):
                run_to(machine, virtual.CONSUMER, virtual.SAVED_RETURN & ~1, 'disabled_reuse')
            model.configure_repeated_requests(enabled=True)
            machine.cpu.set_reg(13, READ_SP + 8)
            machine.cpu.set_reg(1, virtual.CONSUMER | 1)
            machine.cpu.set_reg(14, virtual.SAVED_RETURN)
        run_to(machine, virtual.CONSUMER, virtual.SAVED_RETURN & ~1, 'native_reused_input')
        assert model.snapshot()['issued_test_inputs'] == count
        assert memory.counts['writes'] == before_writes + index + 1
        assert memory.known_words == before_words and memory.word_known_mask(virtual.ADDRESS) == 0xFFFF
        assert machine.diagnostic_memory_read(0x45A08, 4) == before_shadow
        assert machine.opaque_bfe_backup.snapshot()['unknown_bit_mask'] == 0xE000
        assert not model.snapshot()['pending_request_eligible']
    # The Board observes the initial native store as well as both later stores.
    assert model.snapshot()['observed_native_requests'] == model.snapshot()['consumed_observed_requests'] == 3
