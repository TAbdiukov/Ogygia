"""A guarded handoff retains MCU data without inventing DSP-produced values."""
import hashlib
import os

import pytest

from ot208 import sherif
from phoneemu.errors import Trap


def ready_states():
    return dict(
        peer=dict(firmware_sha256=sherif.UNLOCKED_IMAGE_SHA256, phase='complete',
            completed_control_exchange=True, consumed_patch_records=44, chunk_ack_reads=3,
            post_ready_table_records=129, post_ready_table_applied=129,
            post_ready_table_complete=True, post_ready_table_sha256=sherif.POST_TABLE_SHA256),
        configuration=dict(firmware_sha256=sherif.UNLOCKED_IMAGE_SHA256,
            writes=12, expected_writes=12, complete=True, parent_writes=18,
            parent_expected_writes=18, parent_rmw_reads=3, parent_configuration_complete=True),
        audio=dict(firmware_sha256=sherif.UNLOCKED_IMAGE_SHA256,
            writes=18, expected_writes=18, complete=True, native_index=0),
        opaque=dict(enabled=True, issued=True, sequence_pending=False,
            discarded_register_verified=True, unknown_range=[0xBB428, 0xBB42A], unknown_byte_mask=3))


def build_context(image, *, enabled=True):
    states = ready_states()
    words = dict(peer={0x50000010: 0x1111, 0x58000040: 0x2222,
                       0x50000002: 0x6666, 0x5000008A: 0x1111, 0x8030000C: 0x40},
                 configuration={0x58000040: 0x3333, 0x580002A4: 0x4444},
                 audio={0x580002A4: 2, 0x580002A6: 0x5555})
    called = []
    def state(name):
        called.append(('state', name))
        return states[name]
    def authored(name):
        called.append(('words', name))
        return dict(words[name])
    arguments = dict(enabled=enabled, peer_snapshot=lambda: state('peer'),
        configuration_snapshot=lambda: state('configuration'), audio_snapshot=lambda: state('audio'),
        opaque_snapshot=lambda: state('opaque'), peer_words=lambda: authored('peer'),
        configuration_words=lambda: authored('configuration'), audio_words=lambda: authored('audio'))
    memory = sherif.KnownMCUSherif(image, **arguments)
    return dict(memory=memory, states=states, words=words, called=called, image=image, arguments=arguments)


@pytest.fixture
def context(monkeypatch):
    image = b'\xA5' * 0x400000
    monkeypatch.setattr(sherif, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    return build_context(image)


def test_disabled_default_delegates_without_state_reads_or_learning_any_words(context):
    arguments = dict(context['arguments'])
    del arguments['enabled']
    memory = sherif.KnownMCUSherif(context['image'], **arguments)
    assert memory.read_override(0x580003FC, 2) is None
    assert not memory.write_override(0x580003FC, 2, 95)
    assert not memory.try_activate()
    assert context['called'] == [] and memory.known_words == {}
    assert memory.snapshot()['active'] is False


@pytest.mark.parametrize(('stage', 'key'), [
    *((stage, key) for stage, keys in {
        'peer': ('firmware_sha256', 'phase', 'completed_control_exchange', 'consumed_patch_records',
                 'chunk_ack_reads', 'post_ready_table_records', 'post_ready_table_applied',
                 'post_ready_table_complete', 'post_ready_table_sha256'),
        'configuration': ('firmware_sha256', 'writes', 'expected_writes', 'complete', 'parent_writes',
                          'parent_expected_writes', 'parent_rmw_reads', 'parent_configuration_complete'),
        'audio': ('firmware_sha256', 'writes', 'expected_writes', 'complete', 'native_index'),
        'opaque': ('enabled', 'issued', 'sequence_pending', 'discarded_register_verified',
                   'unknown_range', 'unknown_byte_mask'),
    }.items() for key in keys),
])
def test_every_boot_parent_audio_and_opaque_prerequisite_must_precede_handoff(context, stage, key):
    context['states'][stage][key] = None
    memory = context['memory']
    assert memory.read_override(0x58000040, 2) is None
    assert not memory.write_override(0x580003FC, 2, 95)
    assert memory.known_words == {} and not memory.active
    assert not any(kind == 'words' for kind, _ in context['called'])


@pytest.mark.parametrize(('stage', 'key', 'value'), [
    ('peer', 'consumed_patch_records', 43), ('peer', 'chunk_ack_reads', 2),
    ('peer', 'post_ready_table_applied', 128), ('peer', 'completed_control_exchange', 1),
    ('configuration', 'parent_rmw_reads', 2), ('configuration', 'writes', True),
    ('audio', 'writes', 17), ('audio', 'native_index', False),
    ('opaque', 'unknown_byte_mask', True), ('opaque', 'unknown_byte_mask', 4),
    ('opaque', 'unknown_range', [0xBB428, 0xBB42C]),
])
def test_near_matches_and_boolean_integer_aliases_cannot_authorize_data_memory(context, stage, key, value):
    context['states'][stage][key] = value
    assert not context['memory'].try_activate()
    assert context['memory'].known_words == {}


def test_atomic_handoff_uses_latest_mcu_stores_then_one_authoritative_map(context):
    memory = context['memory']
    assert memory.try_activate()
    assert memory.known_words == {
        0x50000010: 0x1111, 0x58000040: 0x3333, 0x580002A4: 2, 0x580002A6: 0x5555}
    assert memory.snapshot()['seed_sources'] == {
        'peer': dict(accepted=2, excluded=3, overrides=0),
        'configuration': dict(accepted=2, excluded=0, overrides=1),
        'audio': dict(accepted=2, excluded=0, overrides=1)}
    assert [name for kind, name in context['called'] if kind == 'words'] == ['peer', 'configuration', 'audio']
    assert memory.write_override(0x58000040, 2, 0xAAAA, pc=0x08185144)
    context['words']['configuration'][0x58000040] = 0xBBBB
    context['words']['audio'][0x580002A4] = 0xCCCC
    copy_of_words = memory.known_words
    copy_of_words[0x58000040] = 0xDDDD
    assert memory.read_override(0x58000040, 2) == 0xAAAA
    assert memory.read_override(0x580002A4, 2) == 2
    assert len([1 for kind, _ in context['called'] if kind == 'words']) == 3
    assert memory.snapshot()['counts']['activations'] == 1


def test_first_new_mcu_store_initializes_exactly_one_word_without_guessing_adjacent_data(context):
    memory = context['memory']
    assert memory.write_override(0x580003FC, 2, 95, pc=0x08185104)
    assert memory.active and memory.read_override(0x580003FC, 2) == 95
    before = memory.known_words
    with pytest.raises(Trap, match='no prior MCU-authored value'):
        memory.read_override(0x580003FE, 2)
    assert memory.known_words == before
    assert memory.snapshot()['counts']['uninitialized_reads'] == 1
    assert 0x58000000 not in memory.known_words and 0x58000002 not in memory.known_words


@pytest.mark.parametrize('address', [
    0x50000000, 0x50000002, 0x5000000E, 0x58000000, 0x5800000E,
    0x5000008A, 0x5000008C, 0x500000A2, 0x500000FC, 0x500000FD,
    0x5000028E, 0x58000504, 0x500007FE, 0x580007FE,
    0x80300000, 0x8030000C, 0x80320010, 0x60000000, 0x60100000, 0x68000000,
    -1, True, None,
])
def test_protocol_registers_bridges_gaps_and_unobserved_capacity_stay_unowned(context, address):
    memory = context['memory']
    assert memory.read_override(address, 2) is None
    assert not memory.write_override(address, 2, 0)
    assert context['called'] == [] and memory.known_words == {}


@pytest.mark.parametrize('address', [0x50000010, 0x50000088, 0x500000FE, 0x5000028C,
                                    0x58000010, 0x58000502])
def test_halfopen_observed_slice_boundaries_can_retain_authored_words(context, address):
    memory = context['memory']
    assert memory.write_override(address, 2, 0xA55A)
    assert memory.read_override(address, 2) == 0xA55A


@pytest.mark.parametrize(('address', 'width'), [
    *((0x580003FC, width) for width in (0, 1, 4, 8, True, 2.0)),
    (0x580003FD, 2), (0x50000011, 2), (0x5000028D, 2), (0x58000503, 2),
])
def test_owned_accesses_are_exact_aligned_halfwords_without_partial_learning(context, address, width):
    memory = context['memory']
    memory.try_activate()
    before = memory.known_words
    with pytest.raises(Trap, match='aligned exact halfword'):
        memory.read_override(address, width)
    with pytest.raises(Trap, match='aligned exact halfword'):
        memory.write_override(address, width, 95)
    assert memory.known_words == before


@pytest.mark.parametrize('value', [True, -1, 0x10000, None, 95.0])
def test_invalid_cpu_data_never_overwrites_known_word(context, value):
    memory = context['memory']
    memory.try_activate()
    before = memory.known_words
    with pytest.raises(Trap, match='unsigned halfword'):
        memory.write_override(0x58000040, 2, value)
    assert memory.known_words == before


@pytest.mark.parametrize(('address', 'value'), [(0x58000041, 2), (True, 2), (0x58000040, None),
                                              (0x58000040, 0x10000), (0x58000040, True)])
def test_bad_seed_fails_atomically_without_replacing_any_partial_source(context, address, value):
    context['words']['audio'][address] = value
    memory = context['memory']
    with pytest.raises(Trap, match='invalid aligned halfword'):
        memory.try_activate()
    assert memory.known_words == {} and memory.seed_sources == {} and not memory.active


def test_readiness_loss_after_activation_stops_instead_of_falling_back_to_stale_legacy_values(context):
    memory = context['memory']
    memory.try_activate()
    before = memory.known_words
    context['states']['peer']['phase'] = 'patches'
    with pytest.raises(Trap, match='proof changed after activation'):
        memory.read_override(0x58000040, 2)
    with pytest.raises(Trap, match='proof changed after activation'):
        memory.write_override(0x58000040, 2, 0)
    assert memory.known_words == before


def test_snapshot_is_metadata_only_and_cannot_activate_or_obtain_a_dsp_result(context):
    memory = context['memory']
    state = memory.snapshot()
    assert not state['active'] and context['called'] == []
    assert 'STRONG INFERENCE' in state['classification'] and state['physical_capacity'].startswith('UNKNOWN')
    assert state['dsp_writes_acknowledgements_algorithm_results_and_irqs'] == 'not implemented'
    memory.try_activate()
    state = memory.snapshot()
    assert state['known_word_count'] == 4
    state['counts']['writes'] = 1000
    state['seed_sources']['peer']['accepted'] = 1000
    assert memory.snapshot()['counts']['writes'] == 0
    assert memory.snapshot()['seed_sources']['peer']['accepted'] == 2


def test_identity_options_and_callback_contract_are_checked(context):
    arguments = context['arguments']
    with pytest.raises(ValueError, match='identity mismatch'):
        sherif.KnownMCUSherif(context['image'][:-1], **arguments)
    with pytest.raises(ValueError, match='external unlocked image'):
        sherif.KnownMCUSherif(None, **arguments)
    with pytest.raises(ValueError, match='boolean'):
        sherif.KnownMCUSherif(context['image'], **(arguments | dict(enabled=1)))
    with pytest.raises(ValueError, match='callbacks'):
        sherif.KnownMCUSherif(context['image'], **(arguments | dict(audio_words=None)))


def test_external_native_two_store_tail_executes_on_guarded_data_memory_fixture():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC
    image = load_unlocked(path)[0].data
    # Readiness is a synthetic component fixture here. The actual prerequisite
    # helpers/opaque discard have independent real-image regressions.
    context = build_context(image)
    memory, writes = context['memory'], []
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image)
    cpu.mem_map(0x58000000, 0x1000)
    def write(cpu, kind, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        assert memory.write_override(address, width, value, pc=cpu.reg_read(UC_ARM_REG_PC))
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x58000000, end=0x580007FF)
    cpu.emu_start(0x08185101, 0x0818510C, count=20)
    assert writes == [(0x08185104, 0x580003FC, 2, 95), (0x0818510A, 0x58000400, 2, 95)]
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x0818510C
    assert memory.read_override(0x580003FC, 2) == memory.read_override(0x58000400, 2) == 95
    with pytest.raises(Trap, match='no prior MCU-authored value'):
        memory.read_override(0x580003FE, 2)


def test_bounded_debug_update_knows_only_bit2_and_never_returns_unknown_representative(context):
    memory = context['memory']
    assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 0
    memory.try_activate()
    before = memory.snapshot()
    assert memory.record_debug_assert_update(value=4, pc=0x0818514E)
    assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 4
    assert sherif.DEBUG_ASSERT_WORD not in memory.known_words
    with pytest.raises(Trap, match='consume unknown bits'):
        memory.read_override(sherif.DEBUG_ASSERT_WORD, 2)
    after = memory.snapshot()
    assert after['partial_words'] == {sherif.DEBUG_ASSERT_WORD:
        dict(representative=4, known_mask=4, unknown_mask=0xFFFB)}
    assert after['partial_word_count'] == 1 and after['stored_word_count'] == before['stored_word_count'] + 1
    assert after['known_word_count'] == before['known_word_count']
    assert after['full_known_words_sha256'] == before['full_known_words_sha256']
    assert after['counts']['partial_updates'] == after['counts']['partial_read_rejections'] == 1
    assert after['counts']['reads'] == before['counts']['reads']
    # Diagnostic mutation cannot make the representative into functional data.
    after['partial_words'][sherif.DEBUG_ASSERT_WORD]['known_mask'] = 0xFFFF
    assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 4


def test_later_full_cpu_overwrite_restores_all16_known_bits_without_reseeding(context):
    memory = context['memory']
    memory.try_activate()
    memory.record_debug_assert_update()
    partial_hash = memory.snapshot()['full_known_words_sha256']
    assert memory.write_override(sherif.DEBUG_ASSERT_WORD, 2, 0xABCD, pc=0x08186000)
    assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 0xFFFF
    assert memory.read_override(sherif.DEBUG_ASSERT_WORD, 2) == 0xABCD
    assert memory.known_words[sherif.DEBUG_ASSERT_WORD] == 0xABCD
    snapshot = memory.snapshot()
    assert snapshot['partial_words'] == {} and snapshot['partial_word_count'] == 0
    assert snapshot['full_known_words_sha256'] != partial_hash
    assert snapshot['counts']['partial_overwrites'] == 1
    assert len([1 for kind, _ in context['called'] if kind == 'words']) == 3


@pytest.mark.parametrize('initialized', ['partial', 'fully_known'])
def test_partial_debug_record_cannot_repeat_or_replace_initialized_data(context, initialized):
    memory = context['memory']
    memory.try_activate()
    if initialized == 'partial':
        memory.record_debug_assert_update()
    else:
        memory.write_override(sherif.DEBUG_ASSERT_WORD, 2, 0)
    before = memory.known_words, memory.word_known_mask(sherif.DEBUG_ASSERT_WORD)
    with pytest.raises(Trap, match='currently uninitialized'):
        memory.record_debug_assert_update()
    assert (memory.known_words, memory.word_known_mask(sherif.DEBUG_ASSERT_WORD)) == before


@pytest.mark.parametrize('changes', [dict(value=0), dict(value=5), dict(value=0xFFFF),
    dict(value=True), dict(value=4.0), dict(value=None), dict(pc=0x0818514C),
    dict(pc=0x0818514F), dict(pc=True), dict(pc=None)])
def test_partial_update_requires_exact_native_store_and_rejects_without_learning_bits(context, changes):
    memory = context['memory']
    memory.try_activate()
    arguments = dict(value=4, pc=0x0818514E) | changes
    with pytest.raises(Trap, match='active exact native store'):
        memory.record_debug_assert_update(**arguments)
    assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 0
    assert memory.snapshot()['counts']['partial_updates'] == 0
    assert memory.snapshot()['partial_words'] == {}


def test_partial_update_cannot_implicitly_activate_or_bypass_lost_readiness(context):
    memory = context['memory']
    with pytest.raises(Trap, match='active exact native store'):
        memory.record_debug_assert_update()
    assert not memory.active and context['called'] == []
    memory.try_activate()
    context['states']['audio']['complete'] = False
    with pytest.raises(Trap, match='proof changed after activation'):
        memory.record_debug_assert_update()
    assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 0


def test_missing_initial_policy_route_cannot_make_the_echo_store_fully_known(context):
    memory = context['memory']
    memory.try_activate()
    for _ in range(2):
        with pytest.raises(Trap, match='bounded partial-known policy'):
            memory.write_override(sherif.DEBUG_ASSERT_WORD, 2, 4, pc=0x0818514E)
        assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) in (0, 4)
        if memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 0:
            memory.record_debug_assert_update()
    assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 4
    assert memory.snapshot()['counts']['writes'] == 0


def test_known_mask_query_is_read_only_and_only_seeds_full_words_as_known(context):
    memory = context['memory']
    for address in (0x58000040, sherif.DEBUG_ASSERT_WORD, 0x50000002, 0x60100000, None, True):
        assert memory.word_known_mask(address) == 0
    assert context['called'] == [] and not memory.active
    memory.try_activate()
    assert all(memory.word_known_mask(address) == 0xFFFF for address in memory.known_words)
    assert memory.word_known_mask(0x58000041) == 0
    assert memory.word_known_mask(0x5000008A) == 0


def test_prior_full_word_component_can_upgrade_masks_without_touching_history_or_sources(context):
    memory = context['memory']
    memory.try_activate()
    memory.write_override(0x580003FC, 2, 95)
    before, called = memory.known_words, list(context['called'])
    del memory._known_masks
    for name in ('partial_updates', 'partial_read_rejections', 'partial_overwrites'):
        del memory.counts[name]
    memory.initialize_known_masks()
    assert memory.known_words == before and context['called'] == called
    assert memory.snapshot()['counts']['activations'] == 1
    assert all(memory.word_known_mask(address) == 0xFFFF for address in before)
    assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 0
    with pytest.raises(ValueError, match='already initialized'):
        memory.initialize_known_masks()


def test_audio_parameter_echo_keeps_unknown_bits_and_full8000_overwrite_restores_them(context):
    memory = context['memory']
    memory.try_activate()
    initial_hash = memory.snapshot()['full_known_words_sha256']
    assert memory.record_audio_par_update(value=3, pc=0x08185526)
    assert memory.word_known_mask(sherif.AUDIO_PAR_WORD) == 3
    assert sherif.AUDIO_PAR_WORD not in memory.known_words
    with pytest.raises(Trap, match='consume unknown bits'):
        memory.read_override(sherif.AUDIO_PAR_WORD, 2)
    state = memory.snapshot()
    assert state['partial_words'][sherif.AUDIO_PAR_WORD] == dict(
        representative=3, known_mask=3, unknown_mask=0xFFFC)
    assert state['full_known_words_sha256'] == initial_hash
    assert memory.write_override(sherif.AUDIO_PAR_WORD, 2, 0x8000, pc=0x081851C0)
    assert memory.word_known_mask(sherif.AUDIO_PAR_WORD) == 0xFFFF
    assert memory.read_override(sherif.AUDIO_PAR_WORD, 2) == 0x8000
    assert sherif.AUDIO_PAR_WORD not in memory.snapshot()['partial_words']


def test_audio_and_debug_partial_updates_are_independent_without_promoting_either(context):
    memory = context['memory']
    memory.try_activate()
    memory.record_debug_assert_update()
    memory.record_audio_par_update()
    assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 4
    assert memory.word_known_mask(sherif.AUDIO_PAR_WORD) == 3
    assert memory.snapshot()['partial_word_count'] == 2
    assert memory.snapshot()['counts']['partial_updates'] == 2
    memory.write_override(sherif.AUDIO_PAR_WORD, 2, 0x8000, pc=0x081851C0)
    assert memory.word_known_mask(sherif.DEBUG_ASSERT_WORD) == 4
    with pytest.raises(Trap, match='consume unknown bits'):
        memory.read_override(sherif.DEBUG_ASSERT_WORD, 2)


@pytest.mark.parametrize('changes', [dict(value=0), dict(value=4), dict(value=0x8003), dict(value=True),
    dict(value=3.0), dict(value=None), dict(pc=0x08185524), dict(pc=0x08185527), dict(pc=None)])
def test_audio_partial_update_requires_the_fixed_known_bits_and_exact_native_store(context, changes):
    memory = context['memory']
    memory.try_activate()
    with pytest.raises(Trap, match='active exact native store'):
        memory.record_audio_par_update(**(dict(value=3, pc=0x08185526) | changes))
    assert memory.word_known_mask(sherif.AUDIO_PAR_WORD) == 0


@pytest.mark.parametrize('initial', ['inactive', 'full', 'partial'])
def test_audio_partial_update_requires_active_currently_uninitialized_word(context, initial):
    memory = context['memory']
    if initial != 'inactive':
        memory.try_activate()
    if initial == 'full':
        memory.write_override(sherif.AUDIO_PAR_WORD, 2, 0x8000, pc=0x081851C0)
    elif initial == 'partial':
        memory.record_audio_par_update()
    mask = memory.word_known_mask(sherif.AUDIO_PAR_WORD)
    with pytest.raises(Trap, match='active exact native store|currently uninitialized'):
        memory.record_audio_par_update()
    assert memory.word_known_mask(sherif.AUDIO_PAR_WORD) == mask


def test_audio_initial_store_cannot_bypass_partial_policy_through_generic_write(context):
    memory = context['memory']
    memory.try_activate()
    with pytest.raises(Trap, match='bounded partial-known policy'):
        memory.write_override(sherif.AUDIO_PAR_WORD, 2, 3, pc=0x08185526)
    assert memory.word_known_mask(sherif.AUDIO_PAR_WORD) == 0
