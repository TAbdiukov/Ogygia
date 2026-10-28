"""Passive admission-observer units with declared bytes, not live RAM fixtures."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ot756.machine import OT756Machine
from ot756.profile import OT756Profile, load_profile
from phoneemu.errors import Trap


class DeclaredImage:
    """Synthetic immutable code witness for the observer's equality checks."""
    def __getitem__(self, span):
        return bytes(index % 251 for index in range(span.start, span.stop))


@pytest.fixture
def observer():
    image = DeclaredImage()
    registers = {4: 0x1000, 5: 0x031680BC, 13: 0x40000, 14: 0x03B48EBB}
    memory = {
        (0x031680BE, 2): b'\x08\0',
        (0x03167FE8, 2): b'\0\x10',
        (0x40014, 4): (0x03B489ED).to_bytes(4, 'little'),
        (0x03B48EB4, 0xB4): image[0xB48EB4:0xB48F68],
        (0x03B48F40, 0x20): image[0xB48F40:0xB48F60],
    }
    events = []
    contacts = [22]
    def contact(*args):
        events.append(('contact', args))
        contacts.remove(22)
    machine = SimpleNamespace(
        firmware=SimpleNamespace(data=image),
        profile=SimpleNamespace(virtual_boot_accessory='diagnostic-uart0', startup_latch=0),
        cpu=SimpleNamespace(cpsr=0x60000033, reg=lambda index: registers[index]),
        memory=SimpleNamespace(descriptors=(SimpleNamespace(base=0x1000, size=0x5F000, permissions='rwx'),)),
        board=SimpleNamespace(keypad=SimpleNamespace(set_contact=contact)),
        read=lambda address, size: memory[address, size],
        last_instruction=(0x03B48F42, 2), startup_contact_phase='unused',
        pending=None, milestones={}, trace=lambda *args, **kwargs: events.append(('trace', args, kwargs)),
        context=lambda: {},
    )
    def mark(name, **fields):
        machine.milestones[name] = True
        events.append(('mark', name, fields))
    machine.mark = mark
    return SimpleNamespace(m=machine, registers=registers, data=memory, events=events, contacts=contacts)


@pytest.mark.parametrize('accessory', ('diagnostic-uart0', 'diagnostic-uart1'))
@pytest.mark.parametrize('rtc', (False, True))
def test_boot_source_observation_marks_without_guest_or_contact_changes(observer, accessory, rtc):
    h = observer
    h.m.profile.virtual_boot_accessory = accessory
    if rtc:
        h.m.profile.startup_latch = 8
        h.registers[4] = 0x1008
        h.data[0x03167FE8, 2] = b'\x08\x10'
        h.data[0x031680BE, 2] = b'\x18\0'
    before = deepcopy(h.registers), deepcopy(h.data), h.m.cpu.cpsr, list(h.contacts), h.m.startup_contact_phase
    OT756Machine._observe_startup_admission(h.m, 2)
    assert (h.registers, h.data, h.m.cpu.cpsr, h.contacts, h.m.startup_contact_phase) == before
    assert h.m.pending is None and h.m.milestones == {'STARTUP_ADMISSION': True}
    assert [event[0] for event in h.events] == ['mark']


@pytest.mark.parametrize('change', ('latch', 'source', 'source-cell', 'accepted'))
def test_alarm_source_requires_exact_native_publication_and_configured_input(observer, change):
    h = observer
    h.m.profile.startup_latch = 8
    h.registers[4] = 0x1008
    h.data[0x03167FE8, 2] = b'\x08\x10'
    h.data[0x031680BE, 2] = b'\x18\0'
    if change == 'latch': h.m.profile.startup_latch = 0
    elif change == 'source': h.registers[4] = 0x1000
    elif change == 'source-cell': h.data[0x03167FE8, 2] = b'\0\x10'
    elif change == 'accepted': h.data[0x031680BE, 2] = b'\x08\0'
    before = deepcopy(h.data), deepcopy(h.registers), list(h.contacts)
    with pytest.raises(Trap, match='boot-accessory startup-admission'):
        OT756Machine._observe_startup_admission(h.m, 2)
    assert (h.data, h.registers, h.contacts) == before
    assert not h.events and not h.m.milestones


def test_explicit_alarm_input_roundtrips_without_changing_profile_defaults(tmp_path):
    import json
    profile = OT756Profile(startup_latch=8, virtual_boot_accessory='diagnostic-uart0')
    path = tmp_path / 'alarm.json'
    path.write_text(json.dumps(profile.snapshot()), encoding='utf-8')
    assert load_profile(path) == profile
    assert OT756Profile().startup_latch == 0


@pytest.mark.parametrize('latch', (True, False, '8', 1, 4, 0x18, 0x1008))
def test_other_cold_latch_inputs_remain_unsupported(latch):
    with pytest.raises(ValueError, match='startup_latch'):
        OT756Profile(startup_latch=latch)


@pytest.mark.parametrize('change', ('mode', 'width', 'predecessor', 'source', 'owner', 'lr',
                                  'stack-alignment', 'stack-extent', 'saved-return', 'source-cell', 'code'))
def test_stale_or_wrong_strap_witness_refuses_before_marking(observer, change):
    h = observer
    width = 2
    if change == 'mode': h.m.cpu.cpsr = 0x60000013
    elif change == 'width': width = 4
    elif change == 'predecessor': h.m.last_instruction = (0x03B48F5A, 2)
    elif change == 'source': h.registers[4] = 0x800
    elif change == 'owner': h.registers[5] += 2
    elif change == 'lr': h.registers[14] = 0x03B489ED
    elif change == 'stack-alignment': h.registers[13] += 2
    elif change == 'stack-extent': h.m.memory.descriptors = ()
    elif change == 'saved-return': h.data[0x40014, 4] = bytes(4)
    elif change == 'source-cell': h.data[0x03167FE8, 2] = b'\0\x08'
    elif change == 'code': h.data[0x03B48EB4, 0xB4] = bytes(0xB4)
    before = deepcopy(h.registers), deepcopy(h.data), list(h.contacts)
    with pytest.raises(Trap, match='boot-accessory startup-admission'):
        OT756Machine._observe_startup_admission(h.m, width)
    assert (h.registers, h.data, h.contacts) == before
    assert not h.m.milestones and not h.events and h.m.pending is None


@pytest.mark.parametrize('accepted,accessory', ((0, 'diagnostic-uart0'), (0x10, 'diagnostic-uart0'),
                                              (8, None), (8, 'unknown')))
def test_unaccepted_or_unconfigured_source_never_claims_admission(observer, accepted, accessory):
    h = observer
    h.data[0x031680BE, 2] = accepted.to_bytes(2, 'little')
    h.m.profile.virtual_boot_accessory = accessory
    OT756Machine._observe_startup_admission(h.m, 2)
    assert not h.m.milestones and not h.events


def test_contact_store_path_keeps_existing_release_semantics(observer):
    h = observer
    h.data[0x031680BE, 2] = b'\x01\0'
    h.m.last_instruction = (0x03B48F5A, 2)
    h.m.startup_contact_phase = 'held'
    h.m.profile.virtual_boot_accessory = None
    before = deepcopy(h.data), deepcopy(h.registers)
    OT756Machine._observe_startup_admission(h.m, 2)
    assert (h.data, h.registers) == before
    assert h.m.startup_contact_phase == 'released-native-admission'
    assert not h.contacts and h.m.milestones == {'STARTUP_ADMISSION': True}
    assert [event[0] for event in h.events] == ['contact', 'trace', 'mark']
