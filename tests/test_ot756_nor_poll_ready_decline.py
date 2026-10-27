"""Readiness negatives preserve native fallback and reject foreign callbacks.

Paired performance measurements stay separate from these focused checks.
Run together with the existing native-cycle/fallback subset.
These tests exercise eligibility directly; they do not run a guest CPU.
"""
from copy import deepcopy

import pytest

from ot756 import nor_poll_yield as poll
from phoneemu.cpu import UnicornCPU
from phoneemu.errors import Trap
from test_ot756_nor_poll_yield import busy
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401


def _fields(owner):
    return object.__getattribute__(owner, '__dict__')


def _replace(owner, **updates):
    values = dict(_fields(owner))
    values.update(updates)
    object.__setattr__(owner, '__dict__', values)


def _probe(m, monkeypatch, mutate, *, invalid_run=None):
    """Restore deliberately malformed host storage before ordinary state reads."""
    view, flash = m.flash_execute, m.flash
    old_view, old_flash = _fields(view), _fields(flash)
    before = (m.cpu.snapshot(), flash.snapshot(),
              deepcopy({k: v for k, v in vars(m.board.timers).items()
                        if k not in ('_machine', 'trace')}))
    witness = view._poll_witness
    witness.active = True
    witness.cycle = (poll.FIRST,)
    witness.next_pc = poll.FIRST
    witness.last_entry = m.instruction_entries
    witness.samples = {poll.FIRST: ('old host sample',)}
    calls = []

    def expensive(*args):
        pytest.fail('negative readiness guard entered the full proof/snapshot')

    try:
        with monkeypatch.context() as patch:
            active_view = mutate(view, flash, patch, calls) or view
            patch.setattr(poll, '_classes_stock', expensive)
            patch.setattr(poll, '_stock', expensive)
            patch.setattr(m.cpu, 'snapshot', expensive)
            m._frame_poll_run = ((16000, m.instruction_entries)
                                 if invalid_run is None else invalid_run)
            if invalid_run is None:
                assert witness.observe(active_view, poll.FIRST, 2) is False
                assert witness.active is False
                assert witness.cycle == ()
                assert witness.next_pc is witness.last_entry is None
                assert witness.samples == {}
            else:
                with pytest.raises(Trap, match='invalid run-local native work witness'):
                    witness.observe(active_view, poll.FIRST, 2)
            assert calls == []
    finally:
        m._frame_poll_run = None
        # Class/property substitutions are undone by the context first.
        object.__setattr__(view, '__dict__', old_view)
        object.__setattr__(flash, '__dict__', old_flash)
        witness.clear()
    after = (m.cpu.snapshot(), flash.snapshot(),
             deepcopy({k: v for k, v in vars(m.board.timers).items()
                       if k not in ('_machine', 'trace')}))
    assert before == after


@pytest.mark.parametrize('mode,status', [('array', 0), ('status', 0x80)])
def test_nonbusy_phase_declines_before_full_proof(controlled_library, monkeypatch,
                                                 mode, status):
    m = busy(controlled_library, mode=2, factory=False)
    _probe(m, monkeypatch,
           lambda view, flash, patch, calls: _replace(flash, mode=mode, status=status))


@pytest.mark.parametrize('owner_name,key_name',
                         [('view', '_mapped_flash'), ('flash', 'mode'), ('flash', 'status')])
def test_colliding_foreign_key_is_never_compared(controlled_library, monkeypatch,
                                                owner_name, key_name):
    m = busy(controlled_library, mode=2, factory=False)

    def mutate(view, flash, patch, calls):
        class Collision:
            def __hash__(self):
                return hash(key_name)

            def __eq__(self, other):
                calls.append('foreign key equality')
                raise AssertionError('foreign key comparison')

        owner = view if owner_name == 'view' else flash
        # Exclude the colliding string before insertion: fixture setup must not
        # compare it to the foreign key before the witness is called.
        values = {Collision(): None}
        values.update({k: v for k, v in _fields(owner).items() if k != key_name})
        object.__setattr__(owner, '__dict__', values)

    _probe(m, monkeypatch, mutate)


@pytest.mark.parametrize('key_name', ['mode', 'status'])
def test_string_subclass_key_is_never_compared(controlled_library, monkeypatch, key_name):
    m = busy(controlled_library, mode=2, factory=False)

    def mutate(view, flash, patch, calls):
        class ForeignKey(str):
            __hash__ = str.__hash__

            def __eq__(self, other):
                calls.append('string subclass equality')
                raise AssertionError('foreign string key comparison')

        values = {ForeignKey(key_name): None}
        values.update({k: v for k, v in _fields(flash).items() if k != key_name})
        object.__setattr__(flash, '__dict__', values)

    _probe(m, monkeypatch, mutate)


@pytest.mark.parametrize('owner_name', ['view', 'flash'])
def test_dictionary_subclass_callbacks_are_not_called(controlled_library, monkeypatch,
                                                      owner_name):
    m = busy(controlled_library, mode=2, factory=False)

    def mutate(view, flash, patch, calls):
        class ForeignDict(dict):
            def __iter__(self):
                calls.append('dictionary iteration')
                raise AssertionError('foreign dictionary iteration')

            def get(self, *args):
                calls.append('dictionary get')
                raise AssertionError('foreign dictionary lookup')

        owner = view if owner_name == 'view' else flash
        object.__setattr__(owner, '__dict__', ForeignDict(_fields(owner)))

    _probe(m, monkeypatch, mutate)


@pytest.mark.parametrize('field,kind', [('mode', 'object'), ('status', 'object'),
                                      ('mode', 'str-subclass'), ('status', 'int-subclass')])
def test_foreign_value_comparisons_are_not_called(controlled_library, monkeypatch,
                                                 field, kind):
    m = busy(controlled_library, mode=2, factory=False)

    def mutate(view, flash, patch, calls):
        class Foreign:
            def __eq__(self, other):
                calls.append('value equality')
                raise AssertionError('foreign value equality')

            def __ne__(self, other):
                calls.append('value inequality')
                raise AssertionError('foreign value inequality')

        class ForeignString(str):
            __eq__, __ne__ = Foreign.__eq__, Foreign.__ne__

        class ForeignInteger(int):
            __eq__, __ne__ = Foreign.__eq__, Foreign.__ne__

        value = (ForeignString('status') if kind == 'str-subclass' else
                 ForeignInteger(0) if kind == 'int-subclass' else Foreign())
        _replace(flash, **{field: value})

    _probe(m, monkeypatch, mutate)


@pytest.mark.parametrize('owner_name', ['view', 'flash'])
def test_changed_dictionary_descriptor_is_not_invoked(controlled_library, monkeypatch,
                                                       owner_name):
    m = busy(controlled_library, mode=2, factory=False)

    def mutate(view, flash, patch, calls):
        def foreign_dictionary(self):
            calls.append('dictionary descriptor')
            raise AssertionError('foreign dictionary descriptor')

        if owner_name == 'view':
            class ForeignView(poll.FlashExecute):
                __slots__ = ()
                __dict__ = property(foreign_dictionary)

            candidate = object.__new__(ForeignView)
            poll._VIEW_DICT.__set__(candidate, dict(_fields(view)))
            patch.setattr(poll, 'FlashExecute', ForeignView)
            return candidate
        else:
            class ForeignFlash(poll.NorFlash):
                __slots__ = ()
                __dict__ = property(foreign_dictionary)

            candidate = object.__new__(ForeignFlash)
            poll._FLASH_DICT.__set__(candidate, dict(_fields(flash)))
            _replace(view, _mapped_flash=candidate)
            patch.setattr(poll, 'NorFlash', ForeignFlash)

    _probe(m, monkeypatch, mutate)


@pytest.mark.parametrize('field', ['_mapped_flash', 'mode', 'status'])
def test_missing_field_declines_without_expensive_proof(controlled_library, monkeypatch, field):
    m = busy(controlled_library, mode=2, factory=False)

    def mutate(view, flash, patch, calls):
        owner = view if field == '_mapped_flash' else flash
        object.__setattr__(owner, '__dict__',
                           {k: v for k, v in _fields(owner).items() if k != field})

    _probe(m, monkeypatch, mutate)


def test_foreign_mapped_owner_is_not_inspected(controlled_library, monkeypatch):
    m = busy(controlled_library, mode=2, factory=False)

    def mutate(view, flash, patch, calls):
        class Foreign:
            def __getattribute__(self, name):
                calls.append('foreign owner read')
                raise AssertionError('foreign owner accessor')

        _replace(view, _mapped_flash=Foreign())

    _probe(m, monkeypatch, mutate)


@pytest.mark.parametrize('owner_name,field', [('instance', 'reg'), ('instance', '_read_register'),
                                            ('class', 'reg'), ('class', '_read_register')])
def test_ready_phase_keeps_foreign_register_readers_uncalled(controlled_library, monkeypatch,
                                                            owner_name, field):
    m = busy(controlled_library, mode=2, factory=False)

    def mutate(view, flash, patch, calls):
        _replace(flash, status=0x80)

        def foreign(*args):
            calls.append('foreign CPU reader')
            raise AssertionError('foreign CPU reader')

        patch.setattr(m.cpu if owner_name == 'instance' else UnicornCPU, field, foreign)

    _probe(m, monkeypatch, mutate)


@pytest.mark.parametrize('run', [(0, 0), (16000,), [16000, 0], (True, 0), (16000, 1)])
def test_nonbusy_phase_preserves_invalid_run_diagnostic(controlled_library, monkeypatch, run):
    m = busy(controlled_library, mode=2, factory=False)
    _probe(m, monkeypatch,
           lambda view, flash, patch, calls: _replace(flash, mode='array'), invalid_run=run)

