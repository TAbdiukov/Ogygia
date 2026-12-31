"""Original-byte guards in controlled copied-code fixtures, not boot evidence."""
from dataclasses import replace

import pytest

from ot756 import text_input
from ot756.text_input import NativeTextInput
from phoneemu.errors import Trap
from test_ot756_rom_library import architectural_state, controlled_library  # noqa: F401
from test_ot756_machine import firmware  # noqa: F401


@pytest.mark.parametrize('address', (0x03DF3FC6, 0x03E62D4E, 0x0001B930,
                                   0x03E38BD8, 0x0001BC14, 0x03E876D0, 0x03E89A86, 0x03F27214),
    ids=('shared-descriptor-tail', 'insertion', 'copied-receive',
         'native-wake-timer', 'copied-timer-booking',
         'browser-alphabetic-filter', 'browser-dictionary-filter', 'browser-plain-filter'))
def test_actual_original_editor_or_copied_code_changes_refuse_atomically(controlled_library, address):
    machine = controlled_library
    adapter = NativeTextInput(machine)
    try:
        assert adapter.supported
        adapter._validate_code()
        original = machine.read(address, 1)
        machine.memory.write_code(address, bytes((original[0] ^ 1,)))
        before = architectural_state(machine), machine.quanta, machine.instruction_entries
        with pytest.raises(Trap, match='original code/table identity'):
            adapter._validate_code()
        assert (architectural_state(machine), machine.quanta, machine.instruction_entries) == before
        assert adapter.active is None and not adapter.pending
    finally:
        adapter.close()


def test_original_receive_retires_while_pending_input_has_no_bound_editor(controlled_library, monkeypatch):
    machine = controlled_library
    machine.profile = replace(machine.profile, virtual_epoch_policy='instruction-budget')
    adapter = NativeTextInput(machine)
    try:
        # Declare an admitted receive frame and queue a character before the
        # editor redraw. The copied instruction itself runs on the real CPU.
        monkeypatch.setattr(adapter, '_safe_boundary', lambda: {'timer_packet': None})
        target = dict(identity=('browser', 1), kind='native_browser', encoding_is_numeric=False)
        monkeypatch.setattr(text_input, 'focused_text_target', lambda _: target)
        adapter.set_enabled(True)
        assert adapter.queue_text('F')['accepted'] == [ord('F')]
        monkeypatch.setattr(text_input, 'focused_text_target', lambda _: None)
        machine.cpu.set_reg(0, 0x99)
        machine.cpu.branch(text_input.BOUNDARY | 1)

        assert machine.run(1, quantum=1, device_ticks=4) == 'budget_exhausted'
        assert machine.cpu.reg(15) == text_input.BOUNDARY + 2
        assert machine.cpu.reg(0) == 0
        assert len(adapter.pending) == 1 and adapter.active is None
    finally:
        adapter.close()
