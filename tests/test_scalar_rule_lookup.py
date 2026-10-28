"""Current-table scalar lookup retains learning order, capacity and fallbacks."""
import ctypes
from types import SimpleNamespace

import pytest

from phoneemu import native_hooks as module
from test_scalar_mmio import ADDRESS, BASE, PC, Scalar


@pytest.fixture
def scalar():
    scalar = Scalar()
    if not hasattr(scalar.cache._helper.library, 'phoneemu_scalar_rule_indices'):
        pytest.skip('optional current-table scalar lookup is unavailable')
    scalar.repeat = 1
    return scalar


def fill_tables(cache, *, polls=128, rules=128):
    cache.counter.poll_count = polls
    cache.scalar.rule_count = rules
    for i in range(polls):
        cache.counter.polls[i] = module._CounterPoll(i*2, PC+4*i, 11, 17, 1)
    for i in range(rules):
        cache.scalar.rules[i] = module._ScalarReadRule(
            i*2, 0, PC+4*i, 0xD3, 0, 4, 0, 11, i, 0)


@pytest.mark.parametrize('fallback', [False, True])
def test_learning_uses_first_current_matches_and_preserves_other_slots(scalar, fallback):
    cache = scalar.cache
    fill_tables(cache)
    # Decoys share two keys, followed by duplicate complete matches. Polls do
    # not include CPSR in their key; scalar rules must include all three keys.
    for i in (83, 96):
        cache.counter.polls[i].pc = PC
        cache.counter.polls[i].offset = ADDRESS-BASE
    for i in (61, 95):
        cache.scalar.rules[i].pc = PC
        cache.scalar.rules[i].offset = ADDRESS-BASE
    cache.scalar.rules[61].cpsr = 0x53
    cache.scalar.rules[96] = cache.scalar.rules[95]
    before_polls = [bytes(row) for row in cache.counter.polls]
    before_rules = [bytes(row) for row in cache.scalar.rules]
    if fallback:
        library = cache._helper.library
        cache._helper.library = SimpleNamespace(**{
            'phoneemu_scalar_rule_indices': None})
    try:
        assert cache.learn_scalar_read(**scalar.proof())
    finally:
        if fallback:
            cache._helper.library = library
    assert cache.counter.poll_count == cache.scalar.rule_count == 128
    assert cache.scalar.rules[95].poll_index == 83
    assert cache.scalar.rules[95].flags == 1
    assert cache.counter.polls[83].value == 7
    assert cache.counter.polls[83].repeat == 1
    assert [i for i, row in enumerate(cache.counter.polls) if bytes(row) != before_polls[i]] == [83]
    assert [i for i, row in enumerate(cache.scalar.rules) if bytes(row) != before_rules[i]] == [95]


def test_learning_reexamines_mutated_tables_and_does_not_reuse_prior_index(scalar):
    cache = scalar.cache
    assert cache.learn_scalar_read(**scalar.proof())
    cache.counter.polls[0].pc += 4
    cache.scalar.rules[0].cpsr = 0x53
    assert cache.learn_scalar_read(**scalar.proof())
    assert cache.counter.poll_count == cache.scalar.rule_count == 2
    assert cache.counter.polls[0].pc == PC+4
    assert cache.scalar.rules[0].cpsr == 0x53
    assert cache.scalar.rules[1].poll_index == 1
    # Clearing only scalar rules retains the existing first current poll.
    cache.invalidate_scalar_reads()
    assert cache.learn_scalar_read(**scalar.proof())
    assert cache.counter.poll_count == 2
    assert cache.scalar.rule_count == 1
    assert cache.scalar.rules[0].poll_index == 1


@pytest.mark.parametrize('fallback', [False, True])
@pytest.mark.parametrize('polls,rules,expected_poll_count', [(128, 0, 128), (0, 128, 1), (128, 128, 128)])
def test_full_tables_preserve_original_failure_and_partial_count_publication(
        scalar, fallback, polls, rules, expected_poll_count):
    cache = scalar.cache
    fill_tables(cache, polls=polls, rules=rules)
    if fallback:
        cache._helper.library = SimpleNamespace(phoneemu_scalar_rule_indices=None)
    before = (bytes(cache.counter.polls), bytes(cache.scalar.rules))
    # PC already exists, but its offset differs: neither table has this key.
    assert not cache.learn_scalar_read(**scalar.proof())
    assert cache.counter.poll_count == expected_poll_count
    assert cache.scalar.rule_count == rules
    assert (bytes(cache.counter.polls), bytes(cache.scalar.rules)) == before


def test_native_lookup_is_read_only_and_bounds_corrupt_counts(scalar):
    cache = scalar.cache
    lookup = cache._helper.library.phoneemu_scalar_rule_indices
    fill_tables(cache)
    before = bytes(cache.counter), bytes(cache.scalar)
    result = lookup(ctypes.byref(cache.scalar), ctypes.byref(cache.counter), PC, 0xD3, 0)
    assert result == 0
    assert (bytes(cache.counter), bytes(cache.scalar)) == before
    for owner, field in ((cache.counter, 'poll_count'), (cache.scalar, 'rule_count')):
        setattr(owner, field, 129)
        assert lookup(ctypes.byref(cache.scalar), ctypes.byref(cache.counter), PC, 0xD3, 0) == (1 << 64)-1
        setattr(owner, field, 128)


def test_foreign_tables_keep_original_callback_and_capacity_order(scalar):
    cache = scalar.cache
    calls = []

    class ForeignPolls:
        def __getitem__(self, index):
            calls.append(('poll', index))
            return SimpleNamespace(pc=PC+4, offset=0)

        def __len__(self):
            calls.append(('poll-capacity',))
            return 1

    class ForeignRules:
        def __getitem__(self, index):
            raise AssertionError('full unmatched polls must decline before scanning rules')

    cache.counter = SimpleNamespace(poll_count=1, polls=ForeignPolls())
    cache.scalar = SimpleNamespace(active=1, rule_count=1, rules=ForeignRules())
    assert not cache.learn_scalar_read(**scalar.proof())
    assert calls == [('poll', 0), ('poll-capacity',)]


def test_replaced_exact_tables_keep_sequential_lookup_when_storage_aliases(scalar):
    cache = scalar.cache
    backing = ctypes.create_string_buffer(32768)
    # The scalar rule count aliases the counter poll count. Reserving a poll
    # exposes an existing rule only after that original first mutation.
    offset = module._CounterMMIOState.poll_count.offset - module._LiveScalarRepeatedState.rule_count.offset
    cache.counter = module._CounterMMIOState.from_buffer(backing)
    cache.scalar = module._LiveScalarRepeatedState.from_buffer(backing, offset)
    cache.scalar.active = 1
    cache.scalar.rules[0] = module._ScalarReadRule(
        ADDRESS-BASE, 0, PC, 0xD3, 0, 4, 0, 19, 0, 0)
    assert cache.learn_scalar_read(**scalar.proof())
    assert cache.scalar.rule_count == cache.counter.poll_count == 1
    assert cache.scalar.rules[0].value == 7


@pytest.mark.parametrize('accessor', ['descriptor', 'getattribute'])
def test_replaced_row_accessors_retain_python_callback_order(scalar, monkeypatch, accessor):
    cache = scalar.cache
    assert cache.learn_scalar_read(**scalar.proof())
    calls = []
    original = module._CounterPoll.pc
    if accessor == 'descriptor':
        def pc(row):
            calls.append('pc')
            return original.__get__(row)
        monkeypatch.setattr(module._CounterPoll, 'pc', property(
            pc, lambda row, value: original.__set__(row, value)))
    else:
        def getattribute(row, name):
            calls.append(name)
            return ctypes.Structure.__getattribute__(row, name)
        monkeypatch.setattr(module._CounterPoll, '__getattribute__', getattribute)
    assert cache.learn_scalar_read(**scalar.proof())
    assert calls == (['pc'] if accessor == 'descriptor' else ['pc', 'offset'])


def test_replaced_inherited_table_accessor_retains_every_python_read(scalar, monkeypatch):
    cache = scalar.cache
    assert cache.learn_scalar_read(**scalar.proof())
    calls = []
    original = module._ScalarRepeatedState.rules
    def rules(state):
        calls.append('rules')
        return original.__get__(state)
    monkeypatch.setattr(module._LiveScalarRepeatedState, 'rules', property(rules))
    assert cache.learn_scalar_read(**scalar.proof())
    assert calls == ['rules']*4
