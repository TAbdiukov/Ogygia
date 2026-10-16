"""Bounded native startup code; controlled bridge fixtures do not prove boot."""
import hashlib
import json
import zipfile
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from ot756 import flash_execute as execute_module
from ot756 import state as state_module
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import architectural_state, controlled_library  # noqa: F401
from test_ot756_flash_execute import RAM, RETURN, STACK, enter, protected, raw_pages, until
from test_ot756_lower_worker import STARTUP_BODIES, guard


INITIALIZER = (0x02ED6D28, 0x02ED6D56)
NEW_PAGES = (0x02ED4000, 0x02ED6000, 0x02ED8000, 0x02EDC000, 0x02EDD000,
             0x02EE4000, 0x02EE5000, 0x02EE6000, 0x02EEB000)
BRIDGES = ((0x02EEB744, 0x03C83788), (0x02EEB754, 0x03C83370),
           (0x02EEB764, 0x03C835DC), (0x02EEB894, 0x00023C20))
LITERALS = (
    (0x02ED4BCC, 0x3019), (0x02ED4BD0, 0x032E6418),
    (0x02ED6DF4, 0x3018), (0x02ED6DF8, 0x032E6428),
    (0x02ED8954, 0x301B), (0x02EDC988, 0x301A), (0x02EDC98C, 0x032E6FD8),
    (0x02EDD4A8, 0x032E9A52), (0x02EDD4AC, 0x032EFBBA),
    (0x02EE4920, 0x032ED2AC), (0x02EE493C, 0x032EFBBB), (0x02EE4940, 0x032EFBAC),
    (0x02EE4A28, 0x032ED2B4), (0x02EE522C, 0x032ED308),
    (0x02EE52F4, 0x3C12), (0x02EE52F8, 0x032ED30C), (0x02EE52FC, 0x05000036),
    (0x02EE643C, 0x301C), (0x02EE6440, 0x032ED2C8),
)


def test_startup_binary_bodies_bridges_and_literals_retain_original_bank_bytes(controlled_library):
    machine = controlled_library
    assert INITIALIZER in execute_module.CODE_RANGES
    for veneer, callee in BRIDGES:
        assert (veneer, veneer + 4) in execute_module.CODE_RANGES
        assert (veneer + 4, veneer + 12) in execute_module.ARM_CODE_RANGES
        assert machine.u32(veneer + 12) == callee | 1
    for page in NEW_PAGES:
        assert any(r.base <= page and page+0x1000 <= r.base+r.size and r.permissions == 'rwx'
                   for r in machine.memory.descriptors)
        assert machine.read(page, 0x1000) == machine.firmware.data[page - 0x02800000:page - 0x02800000 + 0x1000]
    for start, end in STARTUP_BODIES:
        for address in (start, end - 2):
            guard(machine, address, 2, 0x33)
            assert machine.pending is None
    for address, value in LITERALS:
        assert machine.u32(address) == value
        for width, cpsr in ((2, 0x33), (4, 0x13)):
            guard(machine, address, width, cpsr)
            assert machine.pending is None  # Permission only; no data bytes execute.


@pytest.mark.parametrize('address,width,cpsr,allowed', (
    (0x02ED6D28, 4, 0x13, True), (0x02ED6D28, 2, 0x30, True),
    (0x02EEB748, 2, 0x33, True), (0x02EEB744, 4, 0x13, True),
    (0x02EEB748, 2, 0x13, False), (0x02EEB74A, 4, 0x13, False),
    (0x02EEB745, 2, 0x33, False), (0x02EEB750, 2, 0x33, True),
    (0x02EEB750, 4, 0x13, True), (0x02ED6DF4, 2, 0x33, True),
    (0x02ED6D56, 2, 0x33, True), (0x02ED4B4A, 2, 0x33, True),
))
def test_initializer_permission_units_keep_architectural_width_and_alignment(
        controlled_library, address, width, cpsr, allowed):
    machine = controlled_library
    guard(machine, address, width, cpsr)
    if allowed:
        assert machine.pending is None
    else:
        assert machine.pending and machine.pending[0] == 'trap'
        assert 'invalid original code/state/width' in machine.pending[1]


@pytest.mark.parametrize('veneer,callee', BRIDGES)
def test_original_bridge_stops_at_actual_callee_entry_before_its_native_body(controlled_library, veneer, callee):
    """Controlled interworking only; no initializer, resource service or GUI claim."""
    machine = controlled_library
    payload = 0x50200
    machine.write(payload, b'unchanged')
    enter(machine, b'\x18\x47', ((0, 0x1234), (1, payload), (3, veneer | 1), (12, 0xCAFE)))
    before = architectural_state(machine), raw_pages(machine), machine.read(payload, 9), machine.flash.snapshot()
    seen = []
    def record(uc, pc, width, data):
        if pc in (veneer, veneer + 4, veneer + 8, callee) and machine.pending is None:
            seen.append((pc, width, machine.cpu.cpsr & 0x3F))
    hook = machine.uc.hook_add(UC_HOOK_CODE, record)
    try:
        until(machine, callee)
    finally:
        machine.uc.hook_del(hook)
    assert seen == [(veneer, 2, 0x33), (veneer + 4, 4, 0x13),
                    (veneer + 8, 4, 0x13), (callee, 2, 0x33)]
    expected = deepcopy(before[0])
    # Exported r8..r14 live in each bank view. r12 is shared by every mode
    # except FIQ, whose independent bank must remain unchanged.
    for mode, bank in expected['banks'].items():
        if int(mode) != 0x11:
            bank['registers'][4] = callee | 1
    expected['pc'] = callee
    assert architectural_state(machine) == expected
    assert machine.cpu.reg(13) == STACK and machine.cpu.reg(14) == RETURN | 1
    assert machine.read(payload, 9) == before[2] and raw_pages(machine) == before[1]
    after_nor = machine.flash.snapshot()
    assert after_nor.pop('elapsed_ticks') > before[3].pop('elapsed_ticks')
    assert after_nor == before[3] and machine.device_transaction is None
    machine.flash_execute.assert_clean()


def test_saved_new_arm_bridge_restores_then_reaches_upper_entry_without_running_it(controlled_library, tmp_path):
    machine = controlled_library
    veneer, callee = BRIDGES[1]
    enter(machine, b'\x18\x47', ((0, 0x1234), (3, veneer | 1)))
    until(machine, veneer + 4)
    assert machine.cpu.reg(15) == veneer + 4 and machine.cpu.cpsr & 0x3F == 0x13
    path = tmp_path / 'new-arm-bridge.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == protected(machine)
    assert restored.flash_execute.machine is restored
    until(restored, callee)
    assert restored.cpu.reg(0) == 0x1234 and restored.cpu.reg(13) == STACK
    assert restored.cpu.reg(12) == callee | 1
    restored.flash_execute.assert_clean()


def test_v2_mapping_policy_is_rejected_before_replacement_construction(controlled_library, tmp_path, monkeypatch):
    machine = controlled_library
    before = protected(machine)
    path = tmp_path / 'declared-v2.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(execute_module, 'POLICY', 'ot756-protected-nor-c000-interworking-idle-array-retry-v2')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('old lower-map policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


@pytest.mark.parametrize('address', (0x02ED6D28, 0x02ED6DF4, 0x02EEB748, 0x02EEB750, 0x02EEB000))
def test_forged_new_page_code_data_or_padding_cannot_be_adopted(controlled_library, tmp_path, address):
    machine = controlled_library
    before = protected(machine)
    path = tmp_path / 'new-page.ppst'; save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    region = next(r for r in manifest['memory'] if r['base'] <= address < r['base']+r['size'])
    blob = region['blob']
    content = bytearray(members[blob]); content[address-region['base']] ^= 1
    members[blob] = bytes(content)
    manifest['blobs'][blob]['sha256'] = hashlib.sha256(content).hexdigest()
    members['manifest.json'] = json.dumps(manifest).encode()
    forged = tmp_path / 'forged.ppst'
    with zipfile.ZipFile(forged, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    with pytest.raises(ValueError): load_state(machine, forged)
    assert protected(machine) == before


@pytest.mark.parametrize('page', (0x02ED4000, 0x02EEB000))
def test_missing_new_mapping_archive_is_rejected_before_live_adoption(controlled_library, tmp_path, page):
    machine = controlled_library
    before = protected(machine)
    path = tmp_path / 'new-map.ppst'; save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    # V5 has one bank region covering this required page, rather than one
    # descriptor per page. Removing its owner must still reject the archive.
    manifest['memory'] = [r for r in manifest['memory']
                          if not r['base'] <= page < r['base']+r['size']]
    members['manifest.json'] = json.dumps(manifest).encode()
    forged = tmp_path / 'missing-page.ppst'
    with zipfile.ZipFile(forged, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    with pytest.raises(ValueError): load_state(machine, forged)
    assert protected(machine) == before
