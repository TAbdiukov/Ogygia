"""Stored RMW and explicit unavailable input; fixtures do not establish boot."""
from copy import deepcopy
from hashlib import sha256
import json
from types import SimpleNamespace
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.board import Board
from ot756.external_port import (CALLER_LR, CODE_SPANS, CONFIG_LR, CONTROL, FIELD,
    POLICY, READ_SITES, STATUS, STATUS_LR, STATUS_PC, WRITE_SITES)
from ot756.firmware import IMAGE_SHA256
from ot756.machine import OT756Machine
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401


@pytest.fixture(scope='module')
def original_bytes():
    # Synthetic fixture identity guards are separate from native-code evidence.
    data = bytearray(0xBBA1F4)
    for _, offset, size in CODE_SPANS:
        data[offset:offset+size] = bytes((index*13+7) & 255 for index in range(size))
    return bytes(data)


class PortMachine:
    def __init__(self, data):
        self.firmware = SimpleNamespace(sha256=sha256(data).hexdigest(), data=data, file_data=data)
        self.ram = bytearray(0x60000)
        self.memory = SimpleNamespace(descriptors=[SimpleNamespace(
            base=0, size=len(self.ram), permissions='rwx')])
        self.overrides = {}
        self.pc, self.lr, self.sp, self.cpsr = READ_SITES[FIELD], CONFIG_LR, 0x2A2C, 0x33
        self.registers = {0: CONTROL, 1: 0, 4: 0, 5: 0, 6: 0x400, 7: 0x0315F6B0}
        self.cpu = SimpleNamespace(reg=lambda index: self.registers[index])
        self.events = []
        self.board = Board(self)
        self.ram[self.sp+0x14:self.sp+0x18] = CALLER_LR.to_bytes(4, 'little')

    def trace(self, *args, **kwargs):
        self.events.append((args, kwargs))

    def context(self):
        return dict(pc=self.pc, lr=self.lr, sp=self.sp, cpsr=self.cpsr,
                    mode=self.cpsr & 31, state='Thumb' if self.cpsr & 32 else 'ARM')

    def read(self, address, size):
        if 0 <= address and address+size <= len(self.ram):
            return bytes(self.ram[address:address+size])
        offset = address-0x03000000
        return bytes(self.overrides.get(address+index, self.firmware.data[offset+index])
                     for index in range(size))


@pytest.fixture
def machine(original_bytes,monkeypatch):
    # Exercise guards against an actually hashed synthetic image. The separate
    # external fixture uses the production supported-image hash unchanged.
    monkeypatch.setattr('ot756.external_port.IMAGE_SHA256',sha256(original_bytes).hexdigest())
    return PortMachine(original_bytes)


def rmw(machine, address):
    machine.pc = READ_SITES[address]
    old = machine.board.read(address, 2)
    value = ((old & 0xC7FF)+0x2000 if address == FIELD else (old & 0xFF7F)+0x80)
    machine.pc = WRITE_SITES[address]
    machine.registers[1] = value
    machine.board.write(address, 2, value)
    return old, value


def configured(machine):
    rmw(machine, FIELD)
    rmw(machine, CONTROL)
    machine.board.configuration.update({0x0600801C: 7, 0x06008030: 0x8003})
    machine.pc, machine.lr = STATUS_PC, STATUS_LR
    machine.registers[0], machine.registers[4] = STATUS, 0x06008020


def guest_state(machine):
    return bytes(machine.ram), dict(machine.registers), deepcopy(machine.board.interrupts.snapshot())


def test_native_rmw_stores_configuration_without_ready_time_irq_or_guest_changes(machine):
    port = machine.board.external_port
    before = guest_state(machine)
    assert port.configuration == {FIELD: 0, CONTROL: 0}
    assert rmw(machine, FIELD) == (0, 0x2000)
    assert rmw(machine, CONTROL) == (0, 0x80)
    assert port.stage == 'configured' and port.owner_sp == machine.sp
    expected = before[1] | {1: 0x80}
    assert guest_state(machine) == (before[0], expected, before[2])
    assert FIELD not in machine.board.configuration and CONTROL not in machine.board.configuration
    assert port.probe_count == 0 and port.summary()['policy'] == POLICY
    port.validate_state()


@pytest.mark.parametrize('field,control', [(0xFFFF,0xFFFF), (0x8001,0x2003), (1,1)])
def test_rmw_preserves_only_native_retained_fields(machine, field, control):
    port = machine.board.external_port
    port.configuration = {FIELD: field, CONTROL: control}
    assert rmw(machine, FIELD) == (field, (field & 0xC7FF)+0x2000)
    assert rmw(machine, CONTROL) == (control, (control & 0xFF7F)+0x80)
    # Retention algebra is separate from valid saved-state reachability: the
    # supported virtual reset is zero, so invented retained bits cannot load.
    with pytest.raises(ValueError,match='stage-specific'): port.validate_state()
    configured_values = dict(port.configuration)
    machine.pc, machine.lr = STATUS_PC, STATUS_LR
    machine.registers[0], machine.registers[4] = STATUS, 0x06008020
    with pytest.raises(Trap, match='prerequisites'):
        machine.board.read(STATUS, 2)
    assert port.configuration == configured_values and port.probe_count == 0


def test_unavailable_input_returns_zero_only_after_native_prerequisites(machine):
    configured(machine)
    before = guest_state(machine)
    port = machine.board.external_port
    assert machine.board.read(STATUS, 2) == 0
    assert machine.board.read(STATUS, 2) == 0
    assert port.probe_count == 2 and port.stage == 'unavailable'
    assert guest_state(machine) == before
    assert machine.board.interrupts.mask & 0x400 and not machine.board.interrupts.causes
    assert 'physical peripheral identity/absence UNKNOWN' in port.summary()['availability']
    assert 'IRQ10 unsupported' in port.summary()['coverage']
    port.validate_state()
    # Historical probe ownership cannot freeze a returned native stack/pin.
    machine.ram[machine.sp+0x14] ^= 1
    machine.board.configuration[0x06008030] = 3
    port.validate_state()
    with pytest.raises(Trap, match='frame|prerequisites'):
        machine.board.read(STATUS, 2)


def test_status_commands_never_create_ready_bits_or_acknowledge_interrupts(machine):
    configured(machine)
    before = guest_state(machine),machine.board.external_port.summary()
    for command in (0,0x0909,0x0505):
        with pytest.raises(Trap,match='unimplemented write'):
            machine.board.write(STATUS,2,command)
    assert (guest_state(machine),machine.board.external_port.summary()) == before


@pytest.mark.parametrize('replacement', ('canonical-both','mutable-in-place','fake-both'))
def test_image_cache_requires_current_actual_raw_bytes_and_pinned_backings(machine,original_bytes,replacement):
    if replacement == 'canonical-both':
        machine.firmware = FirmwareImage(original_bytes,original_bytes,0x30000000,0,'raw')
    elif replacement == 'mutable-in-place':
        mutable = bytearray(original_bytes)
        machine.firmware.data = machine.firmware.file_data = mutable
    machine.board.read(FIELD,2)
    if replacement == 'mutable-in-place':
        machine.firmware.data[0x50] ^= 1  # Outside code guards; raw identity still changes.
    else:
        changed = bytearray(original_bytes)
        changed[0x50] ^= 1
        changed = bytes(changed)
        if replacement == 'canonical-both':
            object.__setattr__(machine.firmware,'data',changed)
            object.__setattr__(machine.firmware,'file_data',changed)
        else:
            machine.firmware.data = machine.firmware.file_data = changed
            # Its claimed SHA property intentionally still lies about the raw bytes.
    with pytest.raises(Trap,match='raw backing|raw bytes'):
        machine.board.read(FIELD,2)
    assert machine.board.external_port.stage == 'field-read'


@pytest.mark.parametrize('address', (FIELD, CONTROL, STATUS))
@pytest.mark.parametrize('width', (1, 4, 8, True))
def test_only_halfword_accesses_are_admitted(machine, address, width):
    configured(machine) if address == STATUS else None
    if address != STATUS:
        machine.pc = READ_SITES[address]
    before = machine.board.external_port.summary()
    with pytest.raises(Trap, match='external port'):
        machine.board.read(address, width)
    assert machine.board.external_port.summary() == before


@pytest.mark.parametrize('changed', ('pc','lr','arm','mode','sp-align','sp-bound','frame',
    'r0','r4','r5','r6','r7','irq','image','code','literal','caller','helper','owner'))
def test_configuration_read_rejects_foreign_context_without_changing_component(machine, changed):
    port = machine.board.external_port
    if changed == 'pc': machine.pc += 2
    elif changed == 'lr': machine.lr += 2
    elif changed == 'arm': machine.cpsr = 0x13
    elif changed == 'mode': machine.cpsr = 0x32
    elif changed == 'sp-align': machine.sp += 2
    elif changed == 'sp-bound': machine.sp = 0x5FFF0
    elif changed == 'frame': machine.ram[machine.sp+0x14] ^= 1
    elif changed.startswith('r') and changed[1:].isdigit(): machine.registers[int(changed[1:])] ^= 4
    elif changed == 'irq': machine.board.interrupts.mask &= ~0x400
    elif changed == 'image': machine.firmware.sha256 = '0'*64
    elif changed == 'owner': machine.board.external_port = SimpleNamespace()
    else:
        address = {'code':0x03B24DA0,'literal':0x03B24FD8,
                   'caller':0x03B48C56,'helper':0x03BBA1EA}[changed]
        machine.overrides[address] = machine.read(address,1)[0] ^ 1
    with pytest.raises(Trap, match='external port'):
        port.read(FIELD,2)
    assert port.stage == 'reset' and port.probe_count == 0 and port.owner_sp is None


@pytest.mark.parametrize('changed', ('pc','lr','mode','r0','r4','r5','r6','r7','irq',
    'pin-mode','pin-reset','field','control','not-configured','stack-owner'))
def test_unavailable_status_rejects_incomplete_or_foreign_probe(machine, changed):
    configured(machine)
    port = machine.board.external_port
    if changed == 'pc': machine.pc += 2
    elif changed == 'lr': machine.lr = 0x03B24ECB  # A real but unsupported later caller.
    elif changed == 'mode': machine.cpsr = 0x32
    elif changed.startswith('r') and changed[1:].isdigit(): machine.registers[int(changed[1:])] ^= 4
    elif changed == 'irq': machine.board.interrupts.mask &= ~0x400
    elif changed == 'pin-mode': machine.board.configuration[0x0600801C] = 3
    elif changed == 'pin-reset': machine.board.configuration[0x06008030] = 3
    elif changed == 'field': port.configuration[FIELD] = 0
    elif changed == 'control': port.configuration[CONTROL] = 0
    elif changed == 'not-configured': port.stage = 'control-read'
    else:
        machine.sp += 0x20
        machine.ram[machine.sp+0x14:machine.sp+0x18] = CALLER_LR.to_bytes(4,'little')
    with pytest.raises(Trap, match='external port'):
        machine.board.read(STATUS,2)
    assert port.probe_count == 0


@pytest.mark.parametrize('address,width,value', [(FIELD,1,0x2000),(FIELD,4,0x2000),
    (FIELD,2,0),(FIELD,2,True),(FIELD,2,0x12000),(CONTROL,2,0x80)])
def test_write_requires_original_prior_read_register_and_native_rmw_value(machine,address,width,value):
    machine.board.read(FIELD,2)
    machine.pc = WRITE_SITES[address]
    machine.registers[1] = value
    with pytest.raises(Trap, match='external port'):
        machine.board.write(address,width,value)
    assert machine.board.external_port.configuration == {FIELD:0,CONTROL:0}


def test_matching_value_requires_guest_source_register_and_no_implicit_success(machine):
    machine.board.read(FIELD,2)
    machine.pc = WRITE_SITES[FIELD]
    machine.registers[1] = 0
    with pytest.raises(Trap, match='owned configuration RMW'):
        machine.board.write(FIELD,2,0x2000)
    machine.pc = READ_SITES[CONTROL]
    with pytest.raises(Trap, match='before field'):
        machine.board.read(CONTROL,2)


@pytest.mark.parametrize('address', (STATUS+2, 0x02080000, 0x02100000, 0x02180000,
    CONTROL+4, CONTROL+8, CONTROL+12, CONTROL+20))
def test_adjacent_status_commands_stream_and_other_native_config_routes_stay_strict(machine,address):
    configured(machine)
    with pytest.raises(Trap): machine.board.read(address,2)
    with pytest.raises(Trap): machine.board.write(address,2,0)
    assert machine.board.external_port.probe_count == 0


@pytest.mark.parametrize('changed', ('keys','boolean','oversize','stage','probes','owner',
    'missing-frame','field-bits','control-bit','unknown-channels','unknown-pending'))
def test_saved_component_validation_rejects_corrupt_fields_and_stale_services(machine,changed):
    configured(machine)
    port = machine.board.external_port
    if changed == 'keys': port.configuration[CONTROL+4] = 0
    elif changed == 'boolean': port.configuration[FIELD] = True
    elif changed == 'oversize': port.configuration[CONTROL] = 0x10000
    elif changed == 'stage': port.stage = 'ready'
    elif changed == 'probes': port.probe_count = True
    elif changed == 'owner': port.owner_sp = 0xD0C8
    elif changed == 'missing-frame': machine.ram[machine.sp+0x14] ^= 1
    elif changed == 'field-bits': port.configuration[FIELD] = 0
    elif changed == 'control-bit': port.configuration[CONTROL] = 0
    elif changed == 'unknown-channels': port.channels = []
    else: port.pending = {'reply':0}
    with pytest.raises(ValueError, match='external port'): port.validate_state()


@pytest.mark.parametrize('stage', ('reset','field-read','field-written','control-read','configured','unavailable'))
@pytest.mark.parametrize('address', (FIELD,CONTROL))
def test_each_saved_stage_rejects_forged_retained_bits(machine,stage,address):
    port = machine.board.external_port
    if stage != 'reset': machine.board.read(FIELD,2)
    if stage in ('field-written','control-read','configured','unavailable'):
        machine.pc = WRITE_SITES[FIELD]
        machine.registers[1] = 0x2000
        machine.board.write(FIELD,2,0x2000)
    if stage in ('control-read','configured','unavailable'):
        machine.pc = READ_SITES[CONTROL]
        machine.board.read(CONTROL,2)
    if stage in ('configured','unavailable'):
        machine.pc = WRITE_SITES[CONTROL]
        machine.registers[1] = 0x80
        machine.board.write(CONTROL,2,0x80)
    if stage == 'unavailable':
        machine.board.configuration.update({0x0600801C:7,0x06008030:0x8003})
        machine.pc,machine.lr = STATUS_PC,STATUS_LR
        machine.registers[0],machine.registers[4] = STATUS,0x06008020
        machine.board.read(STATUS,2)
    assert port.stage == stage
    port.validate_state()
    port.configuration[address] ^= 1
    with pytest.raises(ValueError,match='stage-specific'): port.validate_state()


def test_minimal_unrelated_board_can_construct_without_firmware_or_external_access():
    machine = SimpleNamespace(context=lambda: {}, trace=lambda *a,**k: None)
    board = Board(machine)
    assert board.external_port.stage == 'reset'
    board.external_port.validate_state()


def controlled_native_configuration(machine):
    """Controlled original instructions, not original reset or a boot milestone."""
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    machine.cpu.set_reg(13,0x2A2C)
    machine.w32(0x2A2C+0x14,CALLER_LR)
    for register,value in ((0,CONTROL),(4,0),(5,0),(6,0x400),(7,0x0315F6B0),(14,CONFIG_LR)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch(READ_SITES[FIELD]|1)
    machine.cpu.run(12)
    assert machine.cpu.reg(15) == 0x03B24E36
    assert machine.board.external_port.configuration == {FIELD:0x2000,CONTROL:0x80}


def native_probe_context(machine):
    machine.board.configuration.update({0x0600801C:7,0x06008030:0x8003})
    machine.cpu.set_reg(0,STATUS)
    machine.cpu.set_reg(4,0x06008020)
    machine.cpu.set_reg(14,STATUS_LR)
    machine.cpu.branch(STATUS_PC|1)


def test_external_image_original_rmw_helper_and_native_error_return(firmware,tmp_path):
    machine = OT756Machine(firmware,output=tmp_path/'controlled',fresh=True)
    controlled_native_configuration(machine)
    before = deepcopy(machine.board.interrupts.snapshot())
    native_probe_context(machine)
    machine.cpu.run(5)
    assert machine.cpu.reg(15) == 0x03B24E6A and machine.cpu.reg(0) == 0
    machine.cpu.run(6)
    assert machine.cpu.reg(15) == 0x03B48C5A
    assert machine.cpu.reg(0) == 0x11001020 and machine.cpu.reg(13) == 0x2A44
    assert machine.board.external_port.probe_count == 1
    assert machine.board.interrupts.snapshot() == before
    assert not machine.flash.path.exists() and not machine.flash.pending
    machine.board.external_port.validate_state()


@pytest.mark.parametrize('point', ('field-read','configured','unavailable'))
def test_external_state_roundtrip_and_reset_keep_component_policy_and_owned_state(firmware,tmp_path,point):
    machine = OT756Machine(firmware,output=tmp_path/'state',fresh=True)
    controlled_native_configuration(machine)
    if point == 'field-read':
        # Separate controlled before-write boundary in the same original code.
        machine = machine.reset()
        machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
        machine.cpu.set_reg(13,0x2A2C)
        machine.w32(0x2A40,CALLER_LR)
        for register,value in ((0,CONTROL),(4,0),(5,0),(6,0x400),(7,0x0315F6B0),(14,CONFIG_LR)):
            machine.cpu.set_reg(register,value)
        machine.cpu.branch(READ_SITES[FIELD]|1)
        machine.cpu.run(1)
    elif point == 'unavailable':
        native_probe_context(machine)
        machine.cpu.run(11)  # Helper and original native failure return.
        # The returned frame is free; later writes must not invalidate history.
        machine.w32(0x2A40,0)
        machine.board.configuration[0x06008030] = 3
    before = machine.board.external_port.summary(),export_context(machine.cpu.save(),machine.cpu)
    saved = tmp_path/f'{point}.ppst'
    save_state(machine,saved)
    restored = load_state(machine,saved)
    assert restored.board.external_port.machine is restored
    assert restored.board.external_port.firmware[0] is restored.firmware
    assert (restored.board.external_port.summary(),export_context(restored.cpu.save(),restored.cpu)) == before
    reset = restored.reset()
    assert reset.board.external_port.configuration == {FIELD:0,CONTROL:0}
    assert reset.board.external_port.stage == 'reset' and reset.board.external_port.probe_count == 0
    assert restored.board.external_port.summary() == before[0]
    if point == 'field-read':
        restored.cpu.run(11)
        assert restored.board.external_port.stage == 'configured'
    assert not reset.flash.path.exists()


@pytest.mark.parametrize('corruption', ('policy','owner','probe-count','stale-channels','config-key'))
def test_bad_external_archives_reject_before_live_guest_or_storage_changes(firmware,tmp_path,corruption):
    machine = OT756Machine(firmware,output=tmp_path/'reject',fresh=True)
    controlled_native_configuration(machine)
    saved = tmp_path/'valid.ppst'
    save_state(machine,saved)
    with zipfile.ZipFile(saved) as archive:
        members = {name:archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    nodes = manifest['graph']['nodes']
    port = next(node for node in nodes if node.get('cls') == 'ot756.external_port.ExternalPort')
    if corruption == 'policy': manifest['identity']['configuration_sha256'] = '0'*64
    elif corruption == 'owner': port['attrs']['owner_sp'] = 0xD0C8
    elif corruption == 'probe-count': port['attrs']['probe_count'] = 1
    elif corruption == 'stale-channels': port['attrs']['channels'] = []
    else:
        values = nodes[port['attrs']['configuration']['ref']]
        values['items'][0][0] += 4
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path/'bad.ppst'
    with zipfile.ZipFile(bad,'w') as archive:
        for name,data in members.items(): archive.writestr(name,data)
    before = machine.board.external_port.summary(),export_context(machine.cpu.save(),machine.cpu),machine.flash.snapshot(),machine.read(0x2A2C,0x18)
    with pytest.raises(ValueError): load_state(machine,bad)
    assert (machine.board.external_port.summary(),export_context(machine.cpu.save(),machine.cpu),machine.flash.snapshot(),machine.read(0x2A2C,0x18)) == before
    assert not machine.flash.path.exists()
