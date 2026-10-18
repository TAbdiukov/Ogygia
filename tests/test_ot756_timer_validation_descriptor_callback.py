"""Host-only descriptor-subclass fallback; no firmware, CPU or archive claim."""
from dataclasses import replace

import pytest

from phoneemu.errors import Trap
from test_ot756_timer_validation_scalar import clock_scalar, scalar_state


def test_custom_permission_membership_retains_every_original_mapping_check():
    class StatefulPermissions(str):
        armed=False
        allow=True
        def __contains__(self,letter):
            if self.armed:
                self.calls.append(letter)
                return self.allow and super().__contains__(letter)
            return super().__contains__(letter)

    clock=clock_scalar(); permissions=StatefulPermissions('rw')
    clock.machine.memory.descriptors[1]=replace(clock.machine.memory.descriptors[1],
        permissions=permissions)
    permissions.calls=[]; permissions.armed=True
    before=scalar_state(clock)
    clock._structure()
    # MemoryRegion accepts str subclasses. Their membership operation need not
    # be pure, so the memo fast path must retain the old r/w check per record.
    assert permissions.calls==['r','w']*len(clock.history)
    assert scalar_state(clock)==before
    permissions.calls.clear(); permissions.allow=False
    with pytest.raises(Trap,match='invalid retired scalar generation/history'):
        clock._structure()
    assert permissions.calls==['r']
    assert scalar_state(clock)==before
