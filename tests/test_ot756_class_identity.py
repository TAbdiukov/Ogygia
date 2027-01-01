"""Fresh optional C identity scans retain the complete Python proof on decline."""
import builtins
import ctypes
import sys

import pytest

from ot756 import clock_history as native
from ot756 import nor_poll_yield as poll
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401


@pytest.fixture
def available():
    validator = native.get_validator()
    if validator is None or validator.class_shapes is None:
        pytest.skip('Optional compatible native class-identity comparator unavailable')
    return validator


def captured(cls):
    return ((cls, tuple(vars(cls).items())),)


def test_scan_is_fresh_after_each_added_removed_and_rebound_attribute(available):
    class Owner:
        first = object()
        second = object()
    expected = captured(Owner)
    assert native.class_shapes_match(expected) is True
    Owner.extra = object()
    assert native.class_shapes_match(expected) is None
    del Owner.extra
    assert native.class_shapes_match(expected) is True
    original = Owner.first
    Owner.first = object()
    assert native.class_shapes_match(expected) is None
    Owner.first = original
    assert native.class_shapes_match(expected) is True
    del Owner.second
    assert native.class_shapes_match(expected) is None


def test_value_equality_and_descriptor_callbacks_are_never_executed(available):
    calls = []
    class Value:
        def __eq__(self, other):
            calls.append('equal')
            raise AssertionError('foreign equality')
    def descriptor(self):
        calls.append('descriptor')
        raise AssertionError('foreign descriptor')
    class Owner:
        value = Value()
        property = property(descriptor)
    expected = captured(Owner)
    assert native.class_shapes_match(expected) is True
    Owner.value = Value()
    assert native.class_shapes_match(expected) is None
    assert calls == []


def test_custom_metaclass_declines_without_attribute_or_hash_callbacks(available):
    calls = []
    class Meta(type):
        def __getattribute__(self, key):
            calls.append(key)
            raise AssertionError('foreign class attribute')
        def __hash__(self):
            calls.append('hash')
            raise AssertionError('foreign metaclass hash')
    class Owner(metaclass=Meta):
        value = object()
    shape = tuple(type.__getattribute__(Owner, '__dict__').items())
    assert native.class_shapes_match(((Owner, shape),)) is None
    assert calls == []


@pytest.mark.parametrize('kind', ('rows-list', 'rows-subclass', 'bad-row', 'bad-owner',
                                  'shape-list', 'pair-list', 'foreign-key', 'empty'))
def test_foreign_input_grammar_declines_without_callbacks(available, kind):
    class Owner:
        value = object()
    class Tuple(tuple):
        def __iter__(self):
            pytest.fail('foreign tuple iteration')
    class Text(str):
        def __hash__(self):
            pytest.fail('foreign key hash')
        def __eq__(self, other):
            pytest.fail('foreign key equality')
    shape = tuple(vars(Owner).items())
    value = ((Owner, shape),)
    if kind == 'rows-list': value = list(value)
    elif kind == 'rows-subclass': value = Tuple(value)
    elif kind == 'bad-row': value = ((Owner,),)
    elif kind == 'bad-owner': value = ((object(), shape),)
    elif kind == 'shape-list': value = ((Owner, list(shape)),)
    elif kind == 'pair-list': value = ((Owner, (list(shape[0]), *shape[1:])),)
    elif kind == 'foreign-key': value = ((Owner, ((Text(shape[0][0]), shape[0][1]), *shape[1:])),)
    elif kind == 'empty': value = ()
    assert native.class_shapes_match(value) is None


@pytest.mark.parametrize('mismatch', (False, True))
def test_repeated_success_and_mismatch_release_type_dictionary_reference(available, mismatch):
    class Owner:
        value = object()
    expected = captured(Owner)
    if mismatch:
        Owner.value = object()
    get_dict = ctypes.pythonapi.PyType_GetDict
    get_dict.argtypes = [ctypes.py_object]
    get_dict.restype = ctypes.py_object
    namespace = get_dict(Owner)
    before = sys.getrefcount(namespace)
    for _ in range(2000):
        assert native.class_shapes_match(expected) is (None if mismatch else True)
    assert sys.getrefcount(namespace) == before


def test_changed_dict_order_uses_original_order_independent_python_proof(available, monkeypatch):
    class Owner:
        first = object()
        second = object()
    expected = captured(Owner)
    original = Owner.first
    del Owner.first
    Owner.first = original
    assert native.class_shapes_match(expected) is None
    monkeypatch.setattr(poll, '_CLASSES', expected)
    monkeypatch.setattr(poll, '_CLASS_SCAN_CAPTURE', expected)
    assert poll._classes_stock() is True


def test_missing_companion_retains_python_positive_and_negative_proofs(monkeypatch):
    monkeypatch.setattr(native, 'get_validator', lambda: None)
    assert poll._classes_stock() is True
    original = poll._CLASSES[0][0]
    monkeypatch.setattr(original, 'unexpected_attribute', object(), raising=False)
    assert poll._classes_stock() is False


@pytest.mark.parametrize('kind', ('unavailable', 'missing-fields', 'foreign-accessor'))
def test_noncanonical_loader_result_declines_without_accessors(monkeypatch, kind):
    class Foreign:
        def __getattribute__(self, name):
            pytest.fail('Foreign validator accessor was executed')
    validator = None if kind == 'unavailable' else object() if kind == 'missing-fields' else Foreign()
    monkeypatch.setattr(native, 'get_validator', lambda: validator)
    assert native.class_shapes_match(poll._CLASSES) is None
    assert poll._classes_stock() is True


@pytest.mark.parametrize('name', ('vars', 'len', 'any'))
def test_shadowed_validation_builtin_cannot_be_bypassed(monkeypatch, name):
    calls = []
    original = getattr(builtins, name)
    def shadow(*args):
        calls.append(name)
        return original(*args)
    def forbidden(*args):
        pytest.fail('native proof bypassed shadowed Python validator')
    monkeypatch.setattr(poll, name, shadow, raising=False)
    monkeypatch.setattr(poll, '_native_class_shapes_match', forbidden)
    assert poll._classes_stock() is True
    assert calls


def test_changed_capture_retains_original_python_qualification(monkeypatch):
    class Owner:
        value = object()
    def forbidden(*args):
        pytest.fail('foreign captured rows entered optional native proof')
    monkeypatch.setattr(poll, '_CLASSES', captured(Owner))
    monkeypatch.setattr(poll, '_native_class_shapes_match', forbidden)
    assert poll._classes_stock() is True


def test_live_stock_class_mutation_is_rejected_on_next_observation(available, monkeypatch):
    assert poll._classes_stock() is True
    cls, shape = poll._CLASSES[0]
    key, original = next((k, v) for k, v in shape if callable(v) and not k.startswith('__'))
    with monkeypatch.context() as patch:
        patch.setattr(cls, key, lambda *args: None)
        assert poll._classes_stock() is False
    assert vars(cls)[key] is original
    assert poll._classes_stock() is True


def test_ft17_batch_rechecks_live_class_and_instance_shadows(available, controlled_library, monkeypatch):
    if available.ft17_owners is None:
        pytest.skip('Optional FT17 owner batch unavailable')
    machine = controlled_library
    view = machine.flash_execute
    args = machine, view, poll._CLASSES, poll._NATIVE_OWNERS
    assert native.ft17_owners_match(*args) is True

    def unexpected(*args):
        pytest.fail('FT17 owner proof invoked a foreign accessor')

    with monkeypatch.context() as patch:
        patch.setattr(type(machine.board), 'timers', property(unexpected), raising=False)
        assert native.ft17_owners_match(*args) is None
        assert not poll._owners_stock(machine, view)
    with monkeypatch.context() as patch:
        patch.setitem(vars(machine.cpu), 'snapshot', unexpected)
        assert native.ft17_owners_match(*args) is None
        assert not poll._owners_stock(machine, view)

    class ForeignCore(poll.CoreMachine):
        board = property(unexpected)

    machine_type = type(machine)
    original_bases = machine_type.__bases__
    try:
        machine_type.__bases__ = (ForeignCore,)
        assert native.ft17_owners_match(*args) is None
    finally:
        machine_type.__bases__ = original_bases
    assert native.ft17_owners_match(*args) is True


def test_ft17_missing_batch_uses_full_python_owner_proof(controlled_library, monkeypatch):
    machine = controlled_library
    view = machine.flash_execute
    monkeypatch.setattr(native, 'get_validator', lambda: None)
    assert poll._owners_stock(machine, view)
    monkeypatch.setitem(vars(machine.flash), '_unit', lambda *args: pytest.fail('foreign NOR method called'))
    assert not poll._owners_stock(machine, view)


def test_prepared_expected_bindings_keep_scanning_live_namespaces(available, monkeypatch):
    if available.shape_prepare is None:
        pytest.skip('Optional immutable shape grammar unavailable')
    available = native.Validator(available.path)
    class Owner:
        value = object()
    expected = captured(Owner)
    program = available.shape_program(expected)
    assert program and available.shape_program(expected) == program
    assert available.shape_match(program, available.type_dict_pointer) == 1
    old = Owner.value
    Owner.value = object()
    assert available.shape_match(program, available.type_dict_pointer) == 0
    Owner.value = old
    assert available.shape_match(program, available.type_dict_pointer) == 1
    with monkeypatch.context() as patch:
        patch.setattr(available, 'shape_match', None)
        patch.setattr(native, 'get_validator', lambda: available)
        assert native.class_shapes_match(expected) is True


def test_prepared_grammar_releases_its_strong_source_reference(available):
    if available.shape_prepare is None:
        pytest.skip('Optional immutable shape grammar unavailable')
    class Owner:
        value = object()
    expected = captured(Owner)
    refs = sys.getrefcount(expected)
    program = available.shape_prepare(expected)
    assert program and sys.getrefcount(expected) == refs+1
    available.native.ot756_class_shapes_release(program)
    assert sys.getrefcount(expected) == refs


@pytest.mark.parametrize('value', ((), [], ((object(),()),), ((type,[]),), ((type,((1,0),)),)))
def test_preparation_declines_bad_grammar_without_retaining_it(available, value):
    if available.shape_prepare is None:
        pytest.skip('Optional immutable shape grammar unavailable')
    refs = sys.getrefcount(value)
    assert not available.shape_prepare(value)
    assert sys.getrefcount(value) == refs
