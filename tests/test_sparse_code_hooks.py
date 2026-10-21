"""Opted-in exact-PC observers preserve callbacks while avoiding range scans."""
import ctypes
import gc
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE

from phoneemu import native_hooks as module
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_pending_code_hooks import pending_backend  # noqa: F401


def core(backend, sparse=True, pending=True):
    machine = CoreMachine(native_hooks=backend, sparse_code_hooks=sparse,
                          grouped_pending_hooks=pending)
    machine.memory.map(MemoryRegion(0x1000, 0x2000, 'sparse fixture', 'rwx', 0))
    machine.write(0x1000, bytes.fromhex('010080e2010080e2feffffea'))
    machine.cpu.branch(0x1000)
    return machine


def dispatcher(machine):
    result = machine.cpu.native_hooks.sparse_code
    if result is None:
        pytest.skip('optional native sparse-code export unavailable')
    return result


def test_sparse_default_and_legacy_fallback(pending_backend):
    machine = core(pending_backend, False)
    assert machine.cpu.native_hooks.sparse_code is None
    helper = module.NativeHooks('python')
    helper.library = SimpleNamespace()
    assert helper.enable_sparse_code_hooks(machine.uc) is None
    assert core('python').cpu.native_hooks.sparse_code is None


def test_exact_address_order_userdata_and_live_same_pc_addition(pending_backend):
    machine = core(pending_backend)
    calls = []
    def first(uc, pc, size, data):
        calls.append(('first', pc, size, data))
        uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append(('new', *args[1:])),
                    'later', begin=pc, end=pc)
    machine.uc.hook_add(UC_HOOK_CODE, first, 'first-data', begin=0x1000, end=0x1000)
    machine.uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append(('second', *args[1:])),
                        'second-data', begin=0x1000, end=0x1000)
    machine.uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append(('next', *args[1:])),
                        'next-data', begin=0x1004, end=0x1004)
    machine.cpu.run(2)
    assert calls == [('first', 0x1000, 4, 'first-data'), ('second', 0x1000, 4, 'second-data'),
                     ('new', 0x1000, 4, 'later'), ('next', 0x1004, 4, 'next-data')]
    assert machine.cpu.reg(0) == 2


def test_exact_address_adapter_preserves_public_argument_validation(pending_backend):
    machine = core(pending_backend)
    calls = []
    callback = lambda uc, pc, size, data: calls.append(data)
    # htype is Unicorn's public keyword, and optional aux arguments are valid.
    machine.uc.hook_add(htype=UC_HOOK_CODE, callback=callback, user_data='keyword',
                        begin=0x1000, end=0x1000, aux1=1, aux2=2)
    for args, kwargs in (
            ((UC_HOOK_CODE, callback, 'first'), dict(user_data='duplicate', begin=0x1000, end=0x1000)),
            ((UC_HOOK_CODE, callback), dict(begin=0x1000, end=0x1000, unknown=True)),
            ((UC_HOOK_CODE, callback, None, 0x1000, 0x1000, 0, 0, 'extra'), {})):
        with pytest.raises(TypeError):
            machine.uc.hook_add(*args, **kwargs)
    machine.cpu.run(1)
    assert calls == ['keyword']


def test_callback_deletes_current_and_later_without_lifetime_loss(pending_backend):
    machine = core(pending_backend)
    calls = []
    first = later = None
    def a(uc, *args):
        calls.append('first')
        uc.hook_del(first); uc.hook_del(later)
    first = machine.uc.hook_add(UC_HOOK_CODE, a, begin=0x1000, end=0x1000)
    later = machine.uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append('later'), begin=0x1000, end=0x1000)
    machine.cpu.run(1)
    machine.cpu.branch(0x1000)
    machine.cpu.run(1)
    assert calls == ['first'] and machine.cpu.reg(0) == 2


@pytest.mark.parametrize('kind', ['stop', 'error', 'interrupt', 'recursive-start'])
def test_stop_and_errors_suppress_later_callbacks_and_guest_instruction(pending_backend, kind):
    machine = core(pending_backend)
    calls = []
    def a(uc, *args):
        calls.append('first')
        if kind == 'stop': uc.emu_stop()
        elif kind == 'error': raise RuntimeError('sparse sentinel')
        elif kind == 'interrupt': raise KeyboardInterrupt('sparse sentinel')
        else: uc.emu_start(0x1000, 0x1004, count=1)
    machine.uc.hook_add(UC_HOOK_CODE, a, begin=0x1000, end=0x1000)
    machine.uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append('later'), begin=0x1000, end=0x1000)
    if kind == 'stop': machine.cpu.run(2)
    elif kind == 'recursive-start':
        dispatcher(machine)
        with pytest.raises(RuntimeError, match='Recursive'): machine.cpu.run(2)
    else:
        with pytest.raises(KeyboardInterrupt if kind == 'interrupt' else RuntimeError): machine.cpu.run(2)
    assert calls == ['first'] and machine.cpu.reg(0) == 0


def test_meter_disabled_then_reports_admission_and_sparse_stop(pending_backend):
    machine = core(pending_backend)
    sparse = dispatcher(machine)
    assert not sparse.meter_snapshot()['enabled']
    machine.cpu.run(1)
    assert sparse.instruction_entries == 0
    sparse.reset_meter()
    machine.uc.hook_add(UC_HOOK_CODE, lambda uc, *args: uc.emu_stop(), begin=0x1008, end=0x1008)
    machine.cpu.run(100)
    assert sparse.meter_snapshot() == dict(enabled=True, entries=1, last_address=0x1004,
        last_size=4, last_seen_address=0x1008, last_seen_size=4, last_seen_admitted=False,
        meaning='preinstruction admissions; later MMIO/CPU aborts require reconciliation')


def test_pending_group_stop_precedes_sparse_and_publishes_nonadmission(pending_backend):
    machine = core(pending_backend)
    sparse = dispatcher(machine)
    calls = []
    gate = machine.cpu.native_hooks.pending_code_hook(machine.uc, lambda uc, *args: uc.emu_stop())
    machine.uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append('sparse'), begin=0x1000, end=0x1000)
    sparse.reset_meter(); gate.arm()
    machine.cpu.run(100)
    assert calls == [] and machine.cpu.reg(0) == 0
    meter = sparse.meter_snapshot()
    assert meter['entries'] == 0 and meter['last_seen_address'] == 0x1000
    assert meter['last_seen_size'] == 4 and not meter['last_seen_admitted']


def test_regular_handles_wrong_engine_limits_and_close_restoration(pending_backend):
    machine = core(pending_backend)
    sparse = dispatcher(machine)
    assert machine.cpu.native_hooks.library.phoneemu_sparse_code_size() == ctypes.sizeof(module._SparseCodeState)
    # Non-exact observers retain their ordinary Unicorn handle/lifetime.
    normal = machine.uc.hook_add(UC_HOOK_MEM_WRITE, lambda *args: None)
    machine.uc.hook_del(normal)
    sparse.ADDRESS_LIMIT = 2
    first = machine.uc.hook_add(UC_HOOK_CODE, lambda *args: None, begin=0x1000, end=0x1000)
    machine.uc.hook_add(UC_HOOK_CODE, lambda *args: None, begin=0x1004, end=0x1004)
    with pytest.raises(ValueError, match='address limit'):
        machine.uc.hook_add(UC_HOOK_CODE, lambda *args: None, begin=0x1008, end=0x1008)
    other = core('native')
    with pytest.raises(ValueError, match='another engine'): other.uc.hook_del(first)
    assert 'hook_add' in machine.uc.__dict__ and 'hook_del' in machine.uc.__dict__
    sparse.close(); sparse.close()
    assert not first.active
    # Restore exactly what preceded this dispatcher. A grouped core may own
    # an independent callback-publication router which must remain active.
    if sparse._saved_add is sparse._missing:
        assert 'hook_add' not in machine.uc.__dict__
    else:
        assert machine.uc.__dict__['hook_add'] is sparse._saved_add
    if sparse._saved_del is sparse._missing:
        assert 'hook_del' not in machine.uc.__dict__
    else:
        assert machine.uc.__dict__['hook_del'] is sparse._saved_del
    with pytest.raises(RuntimeError, match='closed'): sparse.add(0x1000, lambda *args: None)


def test_sparse_callback_and_token_survive_collection(pending_backend):
    machine = core(pending_backend)
    calls = []
    token = machine.uc.hook_add(UC_HOOK_CODE, lambda *args: calls.append(args[1]), begin=0x1000, end=0x1000)
    del token
    gc.collect()
    machine.cpu.run(1)
    assert calls == [0x1000]


def test_closed_callback_slots_keep_explicit_lifetime_limit(pending_backend):
    machine = core(pending_backend)
    sparse = dispatcher(machine)
    sparse.CALLBACK_LIMIT = 2
    first = machine.uc.hook_add(UC_HOOK_CODE, lambda *args: None, begin=0x1000, end=0x1000)
    machine.uc.hook_del(first)
    machine.uc.hook_add(UC_HOOK_CODE, lambda *args: None, begin=0x1000, end=0x1000)
    with pytest.raises(ValueError, match='callback limit'):
        machine.uc.hook_add(UC_HOOK_CODE, lambda *args: None, begin=0x1000, end=0x1000)


def test_callback_preserves_persistent_stop_replacement_and_start_lookup(pending_backend):
    machine = core(pending_backend)
    sparse = dispatcher(machine)
    original = machine.uc.emu_stop
    installed = lambda: original()
    def callback(uc, *args):
        # Install for future instructions without invoking a bypass during this
        # dispatch: supported replacements must survive wrapper restoration.
        uc.emu_stop = installed
    machine.uc.hook_add(UC_HOOK_CODE, callback, begin=0x1000, end=0x1000)
    machine.cpu.run(1)
    assert machine.cpu.reg(0) == 1
    assert machine.uc.__dict__['emu_stop'] is installed
    assert 'emu_start' not in machine.uc.__dict__
    sparse.close()
    assert machine.uc.__dict__['emu_stop'] is installed
