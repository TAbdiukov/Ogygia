"""Original-byte guards in controlled copied-code fixtures, not boot evidence."""
import pytest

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
