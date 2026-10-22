"""Native four-window programmer plus general sparse-storage safety.

Descriptor/stack/return are declared test inputs, not task or boot evidence.
Original table copies, address stores and enable/control arithmetic execute.
"""
from copy import deepcopy
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.window_config import CONTROL, ENABLE, REGISTERS
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa: F401
from test_ot756_flash_execute import until


DESC, STACK, RETURN = 0x52000, 0x53000, 0x50200


def capture(m):
    return (architectural_state(m), deepcopy(m.board.window_config.summary()),
            m.board.interrupts.snapshot(), m.flash.snapshot(), list(m.board.transactions),
            m.pending, m.device_transaction, m.board.timers.elapsed_ticks, m.board.timers.epochs,
            m.read(DESC, 0x28), m.read(STACK-0x50, 0x50))


def enter(m, index, *, flags=3, base=None, limit=None):
    base = 0x4000+index*0x1000 if base is None else base
    limit = base+0x780 if limit is None else limit
    m.write(DESC, bytes(0x28)); m.w32(DESC+4*index, base); m.w32(DESC+0x10+4*index, limit)
    m.write(DESC+0x20, index.to_bytes(2, 'little')+b'\x01\x02\x00')
    m.memory.write_code(RETURN, b'\x00\x20\x70\x47')
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xA0000033)
    for register, value in ((0, DESC), (1, flags), (10, 0xDEAD), (13, STACK), (14, RETURN|1)):
        m.cpu.set_reg(register, value)
    m.cpu.branch(0x03BB90BD)
    return base, limit


@pytest.mark.parametrize('index', range(4))
def test_original_writer_programs_all_four_selectors_without_caller_or_task_catalog(controlled_library, index):
    m = controlled_library; m.board.interrupts.depth = index
    base, limit = enter(m, index, base=0x4000 if index == 1 else 0x03BEB000+index*0x1000)
    before = list(m.board.transactions)
    until(m, RETURN, quantum=1000)
    expected = {ENABLE: 1<<index, CONTROL: 0x11,
                0x06004824+4*index: base&0xFFFF, 0x06004834+4*index: base>>16,
                0x06004804+4*index: limit&0xFFFF, 0x06004814+4*index: limit>>16}
    assert m.board.window_config.configuration == expected
    transactions = list(m.board.transactions)[len(before):]
    assert [(r['operation'], r['address'], r['width']) for r in transactions] == [
        ('write', 0x06004824+4*index, 2), ('write', 0x06004834+4*index, 2),
        ('write', 0x06004804+4*index, 2), ('write', 0x06004814+4*index, 2),
        ('read', ENABLE, 2), ('write', ENABLE, 2), ('write', CONTROL, 2)]
    assert m.cpu.reg(13) == STACK and m.cpu.reg(0) == 0x11
    m.board.window_config.validate_state()
    assert set(vars(m.board.window_config)) == {'machine', 'firmware', 'configuration'}


def test_repeated_native_enable_rmw_preserves_other_channels_and_does_not_copy_payload(controlled_library):
    m = controlled_library
    m.write(0x4000, b'A'*0x780); before = m.read(0x4000, 0x780)
    for index in range(4):
        enter(m, index, flags=1)
        until(m, RETURN, quantum=1000)
        assert m.board.window_config.configuration[ENABLE] == (1<<(index+1))-1
    assert m.read(0x4000, 0x780) == before
    assert CONTROL not in m.board.window_config.configuration


def test_known_storage_is_sparse_and_reads_do_not_create_values_or_cpu_time_irq_work(controlled_library):
    m = controlled_library; component = m.board.window_config
    assert component.configuration == {ENABLE: 0}
    before = capture(m)
    assert component.read(ENABLE, 2) == 0
    for address in REGISTERS:
        if address != ENABLE:
            with pytest.raises(Trap, match='no established reset or stored value'):
                component.read(address, 2)
    assert capture(m) == before
    for address in REGISTERS:
        component.write(address, 2, 0xA55A)
    before = capture(m)
    assert all(component.read(address, 2) == 0xA55A for address in REGISTERS)
    assert capture(m) == before


@pytest.mark.parametrize('mode,depth', ((0x10, 0), (0x12, 2), (0x13, 3), (0x1F, 1)))
def test_ordinary_contexts_do_not_read_frames_code_or_descriptor_inputs(controlled_library, monkeypatch, mode, depth):
    m = controlled_library
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x60000000|mode)
    for register, value in ((10, 0xDEAD), (13, 1), (14, 3), (15, 0x50000)):
        m.cpu.set_reg(register, value)
    m.board.interrupts.depth = depth
    before = capture(m)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', lambda *args: pytest.fail('stored endpoint read caller/guest data'))
        patch.setattr(m.memory, 'write', lambda *args: pytest.fail('stored endpoint wrote guest data'))
        patch.setattr(m.memory, 'write_code', lambda *args: pytest.fail('stored endpoint wrote guest code'))
        m.board.window_config.write(0x06004828, 2, 0x4000)
        assert m.board.window_config.read(0x06004828, 2) == 0x4000
    after = capture(m)
    expected = deepcopy(before[1]); expected['configuration'][0x06004828] = 0x4000
    assert after[1] == expected and after[:1]+after[2:] == before[:1]+before[2:]


@pytest.mark.parametrize('address,width,value', (
    (CONTROL, True, 0), (CONTROL, 1, 0), (CONTROL, 4, 0),
    (CONTROL+2, 2, 0), (ENABLE+4, 2, 0), (True, 2, 0),
    (CONTROL, 2, True), (CONTROL, 2, -1), (CONTROL, 2, 65536),
))
def test_unknown_width_address_or_value_rejects_before_effects(controlled_library, address, width, value):
    m = controlled_library; before = capture(m)
    with pytest.raises(Trap): m.board.window_config.write(address, width, value)
    assert capture(m) == before


@pytest.mark.parametrize('kind', ('read-lease', 'foreign-write', 'fragmented-write', 'pending', 'owner', 'backing'))
def test_real_transaction_and_ownership_conflicts_remain_strict(controlled_library, kind):
    m = controlled_library; component = m.board.window_config
    if kind == 'read-lease': m.device_transaction = (m.board, ENABLE, ENABLE+2)
    elif kind == 'foreign-write': m.device_transaction = (object(), CONTROL, CONTROL+2)
    elif kind == 'fragmented-write': m.device_transaction = (m.board, CONTROL, CONTROL+4)
    elif kind == 'pending': m.pending = ('stop', 'foreign-assist')
    elif kind == 'owner': m.board.window_config = SimpleNamespace()
    else: component.configuration[ENABLE] = True
    before = (architectural_state(m), deepcopy(component.configuration), m.flash.snapshot(),
              m.board.interrupts.snapshot(), m.pending, m.device_transaction)
    with pytest.raises(Trap):
        if kind == 'read-lease': component.read(ENABLE, 2)
        else: component.write(CONTROL, 2, 0x11)
    assert (architectural_state(m), component.configuration, m.flash.snapshot(),
            m.board.interrupts.snapshot(), m.pending, m.device_transaction) == before


def test_exact_current_board_store_lease_is_accepted_without_consuming_or_changing_it(controlled_library):
    m = controlled_library; lease = (m.board, CONTROL, CONTROL+2)
    m.device_transaction = lease
    m.board.window_config.write(CONTROL, 2, 0x1234)
    assert m.device_transaction is lease and m.board.window_config.configuration[CONTROL] == 0x1234


@pytest.mark.parametrize('boundary', (0x03BB90F6, 0x03BB9158))
def test_native_programmer_archives_continue_returned_replacement_without_frame_repair(
        controlled_library, tmp_path, boundary):
    m = controlled_library; enter(m, 1, base=0x4000, limit=0x4780)
    until(m, boundary, quantum=1000)
    before = capture(m); path = tmp_path/'window.ppst'
    save_state(m, path); replacement = load_state(m, path)
    assert replacement is not m and capture(replacement) == before
    until(replacement, RETURN, quantum=1000)
    assert replacement.board.window_config.configuration[0x06004828] == 0x4000
    assert replacement.board.window_config.configuration[0x06004808] == 0x4780
    assert replacement.board.window_config.configuration[ENABLE] == 2
    assert replacement.board.window_config.configuration[CONTROL] == 0x11
    assert capture(m) == before
